#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright 2026 ThxBro Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Agent 预算观测、会话超时与 shell 频次引导。

负责预算超限事件消费、策略切换计数、迭代/会话超时警告注入，以及
shell_execute 合并引导与预算使用提示构造。
"""
import asyncio
import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

# 批次45 shell_execute 频次主动引导阈值
# 累计调用达此值时事中注入脚本合并建议(每会话仅注入一次)
# 阈值依据: 批次44基线 shell=86,目标<50,15次时注入给LLM充足收敛空间
_SHELL_EXECUTE_GUIDANCE_THRESHOLD = 15


class AgentBudgetGuidanceMixin:
    """Agent 预算与会话超时引导职责"""

    def _observe_budget_exceeded(self, tool_name: str) -> None:
        """预算超限观测与策略切换追踪(Batch 39 / 方向3)

        两阶段逻辑:
        1. 策略切换检测: 若上一轮有工具被预算拦截(_last_exceeded_tool),
           且当前调用的是不同工具 → LLM 成功切换策略 → strategy_switch_count++
           若是相同工具 → LLM 未切换 → strategy_switch_retry_count++
        2. 超限事件消费: 从 budget_tracker 队列消费本轮超限事件,
           记录 budget_exceeded_count 并更新 _last_exceeded_tool

        所有操作异常静默降级,绝不阻断主流程。

        Args:
            tool_name: 当前调用的工具名
        """
        if not self._budget_tracker:
            return
        # 1.策略切换检测: 上一轮有工具被拦截,本轮调用新工具
        if self._last_exceeded_tool is not None:
            if tool_name != self._last_exceeded_tool:
                # LLM 切换到不同工具 → 策略切换成功
                if self._metrics:
                    self._metrics.increment("strategy_switch_count")
                logger.info(
                    f"Agent[{self.name}] strategy switch: {self._last_exceeded_tool} → {tool_name}"
                )
            else:
                # LLM 重试相同工具 → 策略未切换(可能未注意到预算超限提示)
                if self._metrics:
                    self._metrics.increment("strategy_switch_retry_count")
            # 清除标记,等待下一次超限事件再触发检测
            self._last_exceeded_tool = None
        # 2.超限事件消费: 检查本轮是否有工具被预算拦截
        exceeded_tool = self._budget_tracker.consume_exceeded_event()
        if exceeded_tool:
            if self._metrics:
                self._metrics.increment("budget_exceeded_count")
            self._last_exceeded_tool = exceeded_tool
            logger.info(
                f"Agent[{self.name}] tool [{exceeded_tool}] budget exceeded, LLM needs to switch strategy"
            )

    def _inject_budget_warnings(
            self,
            iteration: int,
            tool_messages: List[Dict[str, Any]],
            session_start_ts: float,
            session_timeout_injected: bool,
    ) -> bool:
        """注入迭代预算与会话超时警告指令(重构提取)

        两类警告互补:
        - 迭代预算感知: 接近 max_iterations 上限时注入引导 LLM 快速收敛
        - 会话级超时熔断(): 长会话可能迭代未达阈值但时长已超,需注入超时指令

        Args:
            iteration: 当前迭代序号(0-based)
            tool_messages: 当前轮次工具消息列表,警告指令直接 append 到此列表
            session_start_ts: 会话开始时间戳(0表示不启用超时检测)
            session_timeout_injected: 是否已注入超时指令(防止重复注入)

        Returns:
            更新后的 session_timeout_injected 状态
        """
        max_iter = self._agent_config.max_iterations
        warning_threshold = int(max_iter * 0.8)
        critical_threshold = int(max_iter * 0.9)

        # 1.迭代预算感知: 90% → 紧急停止, 80% → 警告收敛
        if iteration >= critical_threshold:
            tool_messages.append({
                "role": "user",
                "content": "【系统紧急指令】你已使用90%的迭代预算，必须立即停止调用工具，基于已有信息直接输出最终结果！不要再调用任何工具！",
            })
        elif iteration >= warning_threshold:
            tool_messages.append({
                "role": "user",
                "content": "【系统警告】你已使用80%的迭代预算，请尽快总结当前发现并给出最终回答，减少不必要的工具调用。",
            })

        # 2.会话级超时熔断
        session_timeout = self._agent_config.session_timeout_seconds
        session_warning = self._agent_config.session_warning_seconds
        if session_timeout > 0 and session_start_ts > 0.0:
            elapsed = asyncio.get_event_loop().time() - session_start_ts
            if elapsed >= session_timeout:
                if not session_timeout_injected:
                    # 首次触发硬超时: 注入完整强制总结指令
                    logger.warning(
                        f"Agent[{self.name}] session [{self._session_id}] has run {int(elapsed)}s, "
                        f"exceeding hard timeout {session_timeout}s, injecting forced summary instruction"
                    )
                    tool_messages.append({
                        "role": "user",
                        "content": f"【系统超时指令】本次会话已运行{int(elapsed / 60)}分钟,超过硬超时阈值。必须立即停止调用任何工具(包括等待类命令),基于已收集的信息给出尽可能完整的最终结果。直接输出结果,不要再调用工具。",
                    })
                    return True
                else:
                    # 批次 38: 硬超时后每次迭代注入简短提醒,强化 LLM 遵守超时指令
                    # 根因: 批次 37 E2E 发现硬超时指令仅注入一次后,LLM 后续迭代忽略
                    # 超时约束继续调用工具,导致"连续第N次触发硬超时"(累计32分钟)
                    tool_messages.append({
                        "role": "user",
                        "content": f"【超时提醒】会话已运行{int(elapsed / 60)}分钟,已超过硬超时阈值。立即停止调用工具,基于已有信息输出最终结果。",
                    })
            elif elapsed >= session_warning and not session_timeout_injected:
                logger.info(
                    f"Agent[{self.name}] session [{self._session_id}] has run {int(elapsed)}s, "
                    f"exceeding soft threshold {session_warning}s, injecting convergence hint (four-step delivery guidance)"
                )
                # 批次45 软警告增强为"停止查询→生成文件→声明路径→总结"四步操作指令
                # 根因: 批次44会话1751s接近超时仍0附件,原"请尽快总结"无附件交付引导
                # 同时设置session_timeout_injected=True防重复注入(原仅硬超时设置)
                tool_messages.append({
                    "role": "user",
                    "content": (
                        f"【系统时间警告】本次会话已运行{int(elapsed / 60)}分钟,接近超时阈值。"
                        f"请立即按以下四步完成交付:"
                        f"1.停止所有数据查询与工具探索;"
                        f"2.基于已收集的数据生成交付物文件(docx/xlsx,保存到/home/ubuntu/,英文或拼音文件名);"
                        f"3.在步骤结果 attachments 字段显式声明文件完整路径;"
                        f"4.输出最终总结回答。不再调用探索类工具。"
                    ),
                })
                session_timeout_injected = True

        # 3.工具调用预算感知(Batch 39 / 方向2): 75% 阈值时注入引导
        # 与 check_and_warn(logger/metrics)互补: check_and_warn 面向运维,
        # 此处面向 LLM,引导其在接近预算上限时切换策略或收敛输出
        if self._budget_tracker:
            try:
                budget_hints = self._build_budget_usage_hints()
                if budget_hints:
                    tool_messages.append({
                        "role": "user",
                        "content": budget_hints,
                    })
            except Exception as e:
                logger.debug(f"Failed to inject tool budget warnings (fallback ignored): {e}")

        # 4.shell_execute 频次主动引导(批次45 )
        # 累计调用达阈值时注入脚本合并建议,每会话仅注入一次
        try:
            shell_guidance = self._build_shell_execute_guidance()
            if shell_guidance:
                tool_messages.append({"role": "user", "content": shell_guidance})
        except Exception as e:
            logger.debug(f"Failed to inject shell_execute frequency guidance (fallback ignored): {e}")

        return session_timeout_injected

    def _build_shell_execute_guidance(self) -> str:
        """构建 shell_execute 频次合并引导(批次45 )

        通过 _shell_profiler.total_calls 获取累计调用次数,超阈值且未注入过时
        返回引导文本并设置标志(每会话仅注入一次)。

        Returns:
            合并引导文本,未超阈值/已注入/无profiler时返回空串
        """
        if self._shell_guidance_injected or self._shell_profiler is None:
            return ""
        total = self._shell_profiler.total_calls
        if total < _SHELL_EXECUTE_GUIDANCE_THRESHOLD:
            return ""
        self._shell_guidance_injected = True
        logger.info(
            f"Agent[{self.name}] session [{self._session_id}] shell_execute called {total} times, "
            f"injecting frequency-merge guidance"
        )
        return (
            f"【系统效率提示】当前已累计调用 shell_execute {total} 次,建议将后续同类操作"
            f"(数据查询/文件处理/计算)合并为单次 Python 脚本调用,显著减少调用次数与 token 消耗。"
        )

    def _build_budget_usage_hints(self) -> str:
        """构建工具预算使用率提示文本(Batch 39 / 方向2)

        扫描所有受预算工具,对使用率 >= 75% 的工具生成提示文本。
        使用率 100% 的工具(已硬拦截)不重复提示(工具层已返回错误信息)。
        每会话每工具仅注入一次(复用 budget_tracker._warned 集合去重)。

        Returns:
            预算提示文本,无工具达 75% 阈值时返回空串
        """
        if not self._budget_tracker:
            return ""
        from app.domain.agents.tools.budget_tracker import _WARNING_RATIO
        hints = []
        for tool_name, budget in self._budget_tracker._budgets.items():
            if budget <= 0:
                continue
            count = self._budget_tracker.get_count(tool_name)
            ratio = count / budget
            # 仅提示 75%~99% 区间(100% 已被工具层硬拦截,LLM 已收到错误)
            if _WARNING_RATIO <= ratio < 1.0:
                hints.append(
                    f"工具[{tool_name}]已使用 {count}/{budget} 次({ratio:.0%}),"
                    f"接近会话级调用上限。请减少该工具的调用,优先复用已有结果或切换替代策略。"
                )
        if not hints:
            return ""
        return "【工具预算提示】" + " ".join(hints)
