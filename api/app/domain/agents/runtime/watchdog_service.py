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

"""Q1进展监督器(Watchdog): 独立于执行循环的过程监督(对齐Super-Agent Watchdog设计)

定位: 预算守卫管"量"(调用次数/token),本监督器管"质"(有没有实质进展)。
两级评估:
1.规则层(零成本,常开): 步骤重复(描述相似度)/工具重复(同名同参)/连续失败
  —— 任意命中才升级语义层,未命中零LLM开销;
2.语义层(fast档轻量LLM,仅规则命中时): 最近轨迹三分类(进展中/跑偏/停滞)。
介入梯度(按连续停滞次数逐级升级,progressing即回落):
1.reprompt: 首次停滞,注入一次性修正提示(不改计划不改memory);
2.force_replan: 连续2次仍停滞,强制走一次计划更新(跳过"省LLM调用"的跳过策略),
  并在提示中要求换路径重排;
3.degrade_delivery: 连续4次仍停滞,停止扩张执行,转总结做阶段性交付(用户可见说明);
4.terminate: 连续6次仍停滞,终止执行并给出可重试错误(用户可见,避免无限烧预算)。
observe模式只记录level与指标、不产生任何动作;enforce模式才按梯度执行。
降级安全: 监督器任何异常静默放行(assessment=none)——监督者故障不影响被监督者。
"""
import asyncio
import logging
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import List, Optional, Tuple

from app.domain.ports.llm.llm import LLM
from app.domain.agents.language import status_text

logger = logging.getLogger(__name__)

# 步骤描述相似度阈值: ≥0.8视为重复描述(对齐search_web查询去重口径)
_STEP_SIMILARITY_THRESHOLD = 0.8
# 工具重复判定窗口: 最近N次调用内同名同参连续出现
_TOOL_REPEAT_WINDOW = 3
# 语义评估输入的最近步骤数(轨迹窗口,防上下文膨胀)
_TRAJECTORY_WINDOW = 5
# 语义层LLM调用超时(秒): 超时保守判stalled,不阻塞执行主链路
_SEMANTIC_TIMEOUT_SECONDS = 8
# 介入升级阈值(连续停滞评估次数;progressing/规则未命中即清零)
_FORCE_REPLAN_STREAK = 2
_DEGRADE_DELIVERY_STREAK = 4
_TERMINATE_STREAK = 6
# 会产生实际动作的level(none/observe不动作)
_ACTION_LEVELS = frozenset({"reprompt", "force_replan", "degrade_delivery", "terminate"})


@dataclass
class WatchdogAssessment:
    """单次监督评估结果"""
    level: str = "none"        # none/reprompt/force_replan/degrade_delivery/terminate
    reason: str = ""           # 触发原因(日志/注入文本依据)
    rule_hits: List[str] = field(default_factory=list)  # 命中规则名(R1/R2/R3)
    semantic_verdict: str = "" # 语义层判定(progressing/drifted/stalled,空=未升级)


class WatchdogService:
    """会话级进展监督器(规则前置+fast档语义评估+分级介入)"""

    def __init__(
            self,
            session_id: str = "",
            fast_llm: Optional[LLM] = None,
            intervention_mode: str = "observe",
    ) -> None:
        """构造函数,完成监督器初始化

        Args:
            session_id: 会话id(日志观测用)
            fast_llm: 轻量快档LLM(语义层专用,None时规则命中即保守判stalled)
            intervention_mode: observe(只告警,默认) / enforce(命中即注入修正提示)
        """
        self._session_id = session_id
        self._fast_llm = fast_llm
        self._intervention_mode = intervention_mode if intervention_mode in ("observe", "enforce") else "observe"
        self._stalled_streak = 0  # 连续停滞评估次数(升级梯度依据,progressing清零)

    @property
    def stalled_streak(self) -> int:
        """当前连续停滞次数(测试与观测用)"""
        return self._stalled_streak

    def reset_escalation(self) -> None:
        """重置升级计数(新用户消息/新计划周期,避免历史停滞影响新请求)"""
        self._stalled_streak = 0

    # ---------------- 规则层 ----------------

    @staticmethod
    def _check_step_repetition(
            recent_descriptions: List[str], language: Optional[str] = None,
    ) -> Optional[str]:
        """R1 步骤重复: 最近两个完结步骤描述相似度过高"""
        if len(recent_descriptions) < 2:
            return None
        prev_desc, curr_desc = recent_descriptions[-2], recent_descriptions[-1]
        ratio = SequenceMatcher(None, prev_desc, curr_desc).ratio()
        if ratio >= _STEP_SIMILARITY_THRESHOLD:
            return status_text("watchdog_reason_step_repetition", language, ratio=ratio)
        return None

    @staticmethod
    def _check_tool_repetition(
            recent_calls: List[Tuple[str, str]], language: Optional[str] = None,
    ) -> Optional[str]:
        """R2 工具重复: 窗口内同名同参调用连续出现"""
        if len(recent_calls) < _TOOL_REPEAT_WINDOW:
            return None
        window = recent_calls[-_TOOL_REPEAT_WINDOW:]
        if len({(name, args) for name, args in window}) == 1:
            name = window[0][0]
            return status_text(
                "watchdog_reason_tool_repetition", language, count=_TOOL_REPEAT_WINDOW, name=name,
            )
        return None

    @staticmethod
    def _check_consecutive_failures(
            statuses: List[str], language: Optional[str] = None,
    ) -> Optional[str]:
        """R3 连续失败: 最近两个完结步骤均失败"""
        if len(statuses) < 2:
            return None
        if statuses[-1] == "failed" and statuses[-2] == "failed":
            return status_text("watchdog_reason_consecutive_failures", language)
        return None

    # ---------------- 语义层 ----------------

    async def _semantic_classify(
            self, trajectory_text: str, language: Optional[str] = None,
    ) -> str:
        """语义层三分类(fast档): progressing/drifted/stalled,异常降级stalled保守介入

        对齐task_type_classifier轻量调用范式(invoke纯文本+关键词判定+超时降级),
        避免JSON格式化依赖,单次调用预期<2s。

        Args:
            trajectory_text: 最近步骤轨迹摘要文本
            language: 工作语言(评估提示词按此选择;None=中文母版)

        Returns:
            三分类判定;LLM不可用/超时/解析失败返回"stalled"(保守触发reprompt)
        """
        if self._fast_llm is None:
            return "stalled"
        from app.domain.agents.prompts.fragments import (
            WATCHDOG_ASSESS_PROMPT_ZH,
            WATCHDOG_ASSESS_PROMPT_EN,
        )
        template = (
            WATCHDOG_ASSESS_PROMPT_ZH if language in (None, "zh") else WATCHDOG_ASSESS_PROMPT_EN
        )
        try:
            prompt = template.format(trajectory=trajectory_text)
            response = await asyncio.wait_for(
                self._fast_llm.invoke(
                    messages=[{"role": "user", "content": prompt}],
                    tools=None,
                    response_format=None,
                ),
                timeout=_SEMANTIC_TIMEOUT_SECONDS,
            )
            raw = (response.get("content") or "").strip().lower()
            if "进展" in raw or "progressing" in raw:
                return "progressing"
            if "跑偏" in raw or "drifted" in raw:
                return "drifted"
            return "stalled"
        except Exception as e:
            logger.debug(f"Watchdog semantic assessment raised an error (conservatively judged stalled): session={self._session_id}, err={e}")
            return "stalled"

    # ---------------- 评估入口 ----------------

    async def assess(
            self,
            done_step_digests: List[Tuple[str, str, str]],   # [(status, description, result摘要)]
            recent_tool_calls: List[Tuple[str, str]],         # [(function_name, args_json)]
            language: Optional[str] = None,
    ) -> WatchdogAssessment:
        """两级评估入口: 规则层未命中直接none;命中后语义层复核定级

        Args:
            done_step_digests: 已完结步骤摘要(status: completed/failed)
            recent_tool_calls: 最近工具调用(时间序)
            language: 工作语言(用户可见原因与说明按此渲染;None=中文)

        Returns:
            评估结果(level=reprompt时调用方按模式决定是否注入修正提示)
        """
        try:
            window = done_step_digests[-_TRAJECTORY_WINDOW:]
            statuses = [d[0] for d in window]

            rule_hits: List[str] = []
            reasons: List[str] = []
            hit = self._check_step_repetition([d[1] or "" for d in window], language)
            if hit:
                rule_hits.append("R1_step_repetition"); reasons.append(hit)
            hit = self._check_tool_repetition(recent_tool_calls, language)
            if hit:
                rule_hits.append("R2_tool_repetition"); reasons.append(hit)
            hit = self._check_consecutive_failures(statuses, language)
            if hit:
                rule_hits.append("R3_consecutive_failures"); reasons.append(hit)

            if not rule_hits:
                self._stalled_streak = 0  # 无停滞证据: 清空升级计数,恢复常规监督
                assessment = WatchdogAssessment(level="none")
                # 命中率分母: 规则未命中的观察评估同样计数(verdict=rule_miss)
                self._record_assessment(assessment, "rule_miss")
                return assessment

            # 语义层复核: progressing则放行(规则误报),drifted/stalled则按梯度升级
            trajectory_text = "\n".join(
                f"- [{st}] {desc[:80]} => {res[:60]}" for st, desc, res in window
            )
            verdict = await self._semantic_classify(trajectory_text, language)
            if verdict == "progressing":
                self._stalled_streak = 0
                level = "none"
            else:
                self._stalled_streak += 1
                level = self._escalate_level()
            assessment = WatchdogAssessment(
                level=level,
                reason="; ".join(reasons),
                rule_hits=rule_hits,
                semantic_verdict=verdict,
            )
            logger.warning(
                f"Watchdog assessment: session={self._session_id}, rules={rule_hits}, "
                f"verdict={verdict}, level={assessment.level}, reason={assessment.reason}"
            )
            self._record_metrics(assessment)
            # 命中率分母: 规则命中路径同样计入评估总数(与介入数同标签口径)
            self._record_assessment(assessment)
            return assessment
        except Exception as e:
            # 监督者故障静默放行: 绝不影响执行主链路
            logger.warning(f"Watchdog assessment raised an error (silently passing): session={self._session_id}, err={e}")
            assessment = WatchdogAssessment(level="none")
            self._record_assessment(assessment, "error")
            return assessment

    def _escalate_level(self) -> str:
        """按连续停滞次数返回介入级别(与模式无关,模式仅决定是否执行动作)"""
        if self._stalled_streak >= _TERMINATE_STREAK:
            return "terminate"
        if self._stalled_streak >= _DEGRADE_DELIVERY_STREAK:
            return "degrade_delivery"
        if self._stalled_streak >= _FORCE_REPLAN_STREAK:
            return "force_replan"
        return "reprompt"

    def decide_action(self, assessment: WatchdogAssessment) -> str:
        """本次评估是否产生动作: observe恒none,enforce按level执行

        Returns:
            none / reprompt / force_replan / degrade_delivery / terminate
        """
        if self._intervention_mode != "enforce":
            return "none"
        return assessment.level if assessment.level in _ACTION_LEVELS else "none"

    def should_inject(self, assessment: WatchdogAssessment) -> bool:
        """是否注入修正提示(一级介入,保留既有语义供旧调用方使用)

        Args:
            assessment: 评估结果
        """
        return self.decide_action(assessment) == "reprompt"

    @staticmethod
    def build_correction_hint(
            assessment: WatchdogAssessment, language: Optional[str] = None,
    ) -> str:
        """构造注入提示: 一二级为修正提示,其中force_replan要求强制重排计划

        Args:
            assessment: 评估结果
            language: 工作语言(注入提示按此选择;None=中文母版)
        """
        from app.domain.agents.prompts.fragments import (
            WATCHDOG_CORRECTION_TEMPLATE_ZH,
            WATCHDOG_CORRECTION_TEMPLATE_EN,
            WATCHDOG_REPLAN_TEMPLATE_ZH,
            WATCHDOG_REPLAN_TEMPLATE_EN,
        )
        if assessment.level == "force_replan":
            template = (
                WATCHDOG_REPLAN_TEMPLATE_ZH if language in (None, "zh")
                else WATCHDOG_REPLAN_TEMPLATE_EN
            )
            return template.format(reason=assessment.reason)
        template = (
            WATCHDOG_CORRECTION_TEMPLATE_ZH if language in (None, "zh")
            else WATCHDOG_CORRECTION_TEMPLATE_EN
        )
        return template.format(reason=assessment.reason)

    @staticmethod
    def build_user_notice(
            assessment: WatchdogAssessment, language: Optional[str] = None,
    ) -> str:
        """构造用户可见说明(三级降级交付/四级终止),一二级无用户可见文案

        Args:
            assessment: 评估结果
            language: 工作语言(用户可见说明按此渲染;None=中文)
        """
        if assessment.level == "degrade_delivery":
            return status_text("watchdog_degrade_notice", language, reason=assessment.reason)
        if assessment.level == "terminate":
            return status_text("watchdog_terminate_notice", language, reason=assessment.reason)
        return ""

    @staticmethod
    def _record_metrics(assessment: WatchdogAssessment) -> None:
        """指标埋点(失败静默)"""
        try:
            from app.core.metrics import WATCHDOG_INTERVENTION
            WATCHDOG_INTERVENTION.labels(
                level=assessment.level, verdict=assessment.semantic_verdict or "rule_only",
            ).inc()
        except Exception as e:
            logger.debug(f"Watchdog metrics recording raised an error (ignored): {e}")

    @staticmethod
    def _record_assessment(assessment: WatchdogAssessment, verdict: str = "") -> None:
        """评估总数埋点(命中率分母,失败静默)

        与watchdog_intervention_total同标签口径(level/verdict),未介入的
        观察评估也计数,使命中率=介入数/评估数可算。

        Args:
            assessment: 本次评估结果
            verdict: 显式语义标签(rule_miss规则未命中/error评估异常);
                空时取语义判定,规则命中但无语义判定回退rule_only
        """
        try:
            from app.core.metrics import WATCHDOG_ASSESSMENT
            WATCHDOG_ASSESSMENT.labels(
                level=assessment.level,
                verdict=verdict or assessment.semantic_verdict or "rule_only",
            ).inc()
        except Exception as e:
            logger.debug(f"Watchdog assessment metrics recording raised an error (ignored): {e}")