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

"""Agent 工具执行：缓存/去重、失败熔断、归档与预截断。

包装工具调用全链路：审批门禁与双层连续失败熔断、缓存命中与幂等去重、
失败重试、超长结果归档与高压力预截断，以及预算/指标观测。
"""
import asyncio
import hashlib
import json
import logging
from typing import Any, Dict, List, Optional

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.base import BaseTool
from app.domain.agents.tools.tool_approval import APPROVAL_INTENT_TEXT_WINDOW
from app.domain.memory.models.memory import Memory, _HIGH_PRESSURE_TRUNCATE_MAX

logger = logging.getLogger(__name__)

# Q3审批意图识别: 运行时注入的"伪user消息"识别标记。执行query/前序步骤摘要
# 以role=user写入记忆,含"严禁重复执行""用户侧已明确拒绝"等系统措辞,
# 不能作为用户是否批准高危操作的依据
_INJECTED_USER_TEXT_PREFIX = "你正在执行任务"
_INJECTED_USER_TEXT_MARKER = "【前序步骤完成情况"


class AgentToolMixin:
    """Agent 工具执行、熔断与结果治理职责"""

    @staticmethod
    def _tool_call_failure_key(tool_name: str, arguments: Dict[str, Any]) -> str:
        """构建熔断键: 工具名+参数规范化摘要(标识一次"相同的调用")"""
        args_digest = json.dumps(arguments, sort_keys=True, ensure_ascii=False, default=str)
        return f"{tool_name}:{hashlib.sha256(args_digest.encode('utf-8')).hexdigest()[:16]}"

    @staticmethod
    def _is_tool_business_failure(result: ToolResult) -> bool:
        """判定工具结果是否为失败(含MCP透传业务JSON中的success=false)"""
        if result.success is False:
            return True
        data = getattr(result, "data", None)
        if isinstance(data, str) and data.lstrip()[:1] == "{":
            try:
                payload = json.loads(data)
                if isinstance(payload, dict) and payload.get("success") is False:
                    return True
            except (ValueError, TypeError):
                pass
        return False

    def set_user_utterance(self, text: Optional[str]) -> None:
        """记录本invoke用户原始输入(Q3审批意图识别事实源)

        必须由Flow入口传入本条用户消息原文: 记忆中role=user的文本混有运行时
        注入的任务指令(EXECUTION_PROMPT/前序步骤摘要),含"严禁/拒绝"等系统
        措辞,直接扫描会把用户批准误判为拒绝。

        Args:
            text: 用户消息原文;None/空串时清空(下次回退内存提取并过滤注入)
        """
        self._user_utterance = (text or "").strip()

    def _recent_user_texts(
        self, limit: int = APPROVAL_INTENT_TEXT_WINDOW,
    ) -> List[str]:
        """提取最近用户消息文本(新→旧,Q3审批意图识别输入)

        优先返回本invoke用户原话;无原话时才回退记忆(多模态取text块拼接,
        并跳过运行时注入的伪user消息,防系统措辞污染意图判定)。
        """
        utterance = getattr(self, "_user_utterance", "")
        if utterance:
            return [utterance]
        memory = getattr(self, "_memory", None)
        if memory is None:
            return []
        texts: List[str] = []
        for message in reversed(memory.get_messages()):
            if len(texts) >= limit:
                break
            if Memory.get_message_role(message) != "user":
                continue
            content = message.get("content")
            if isinstance(content, list):
                content = " ".join(
                    block.get("text", "")
                    for block in content
                    if isinstance(block, dict) and block.get("type") == "text"
                )
            if not isinstance(content, str):
                continue
            # 运行时注入的任务指令不是用户表态(EXECUTION_PROMPT开头/前序步骤摘要)
            if content.lstrip().startswith(_INJECTED_USER_TEXT_PREFIX):
                continue
            if _INJECTED_USER_TEXT_MARKER in content:
                continue
            texts.append(content)
        return texts

    def _tool_approval_decision(self, function_name: str, function_args: Dict[str, Any]) -> Optional[str]:
        """查询该调用的审批决策附注(门禁未构建或read直通时None)"""
        gate = getattr(self, "_tool_approval_gate", None)
        if gate is None:
            return None
        return gate.get_decision(function_name, function_args)

    async def _invoke_tool_with_failure_guard(
            self, tool: BaseTool, tool_name: str, arguments: Dict[str, Any],
            tool_call_id: str = "") -> ToolResult:
        """带双层连续失败熔断的工具调用(_invoke_tool守卫包装)

        - L1参数级: 同一工具+相同参数连续失败 _TOOL_FAILURE_STREAK_LIMIT 次
          后短路,防LLM原样重试刷轮次;
        - L2工具级: 同一工具任意参数连续失败 _TOOL_LEVEL_FAILURE_STREAK_LIMIT
          次后整体熔断,防LLM变换参数绕过L1继续无效尝试;
        - 任一次成功同时复位两层计数(服务恢复后可继续使用)。
        - Q3审批门禁: 副作用工具调用前检查(off时门禁为None零开销;
          enforce拦截dangerous并返回引导结果,read直通不进门禁)
        - E4 Thread链: tool_call_id 透传至归档登记(句柄的source_event_id)
        """
        # Q3工具审批门禁: 拦截在熔断检查之前(策略拦截非失败,不污染熔断计数)
        approval_gate = getattr(self, "_tool_approval_gate", None)
        if approval_gate is not None:
            allowed, intercept_result = await approval_gate.check_and_audit(
                tool_name, arguments, recent_user_texts=self._recent_user_texts(),
            )
            if not allowed:
                return intercept_result
        streaks = getattr(self, "_failure_streaks", None)
        if streaks is None:
            streaks = self._failure_streaks = {}
        tool_streaks = getattr(self, "_tool_failure_streaks", None)
        if tool_streaks is None:
            tool_streaks = self._tool_failure_streaks = {}
        key = self._tool_call_failure_key(tool_name, arguments)
        # L2工具级检查在前(更强约束,覆盖一切参数变体)
        if tool_streaks.get(tool_name, 0) >= self._TOOL_LEVEL_FAILURE_STREAK_LIMIT:
            logger.warning(
                f"Agent[{self.name}] tool [{tool_name}] has failed consecutively "
                f"{tool_streaks[tool_name]} times (including varied arguments); tool-level circuit breaker tripped for this call, guiding stop-loss"
            )
            return ToolResult(
                success=False,
                message=(
                    f"该工具已连续失败{tool_streaks[tool_name]}次(含不同参数尝试),"
                    f"表明该工具或其后端服务当前不可用,系统已对该工具整体熔断。"
                    f"严禁继续调用该工具(包括变更参数重试);请立即止损:"
                    f"向用户说明失败现象与影响,或改用其他工具/方案完成任务。"
                ),
            )
        # L1参数级检查
        if streaks.get(key, 0) >= self._TOOL_FAILURE_STREAK_LIMIT:
            logger.warning(
                f"Agent[{self.name}] tool [{tool_name}] same call has failed consecutively "
                f"{streaks[key]} times, circuit breaker tripped for this call, guiding stop-loss"
            )
            return ToolResult(
                success=False,
                message=(
                    f"该调用已连续失败{self._TOOL_FAILURE_STREAK_LIMIT}次(相同工具与参数),"
                    f"系统已熔断本次调用。此错误为非瞬时错误,严禁继续以相同方式重试;"
                    f"请立即停止该路径:向用户说明失败原因与影响,或改用其他工具/方案完成任务。"
                ),
            )
        result = await self._invoke_tool(tool, tool_name, arguments, tool_call_id=tool_call_id)
        if self._is_tool_business_failure(result):
            streaks[key] = streaks.get(key, 0) + 1
            tool_streaks[tool_name] = tool_streaks.get(tool_name, 0) + 1
        else:
            streaks.pop(key, None)
            tool_streaks.pop(tool_name, None)
        return result

    async def _archive_tool_result_if_oversized(
            self, result: ToolResult, tool_name: str, tool_call_id: str = "") -> ToolResult:
        """超长工具结果外置归档(truncate-and-store, 借鉴Hermes web_tools管道)

        截断/预截断之后原文不可恢复是上下文治理的唯一缺口(浏览器翻页后快照过期、
        shell历史输出滚出均无法重取)。本方法在进入截断管线之前把完整原文归档到
        沙箱文件,并在message追加恢复引用——引用随message在后续所有截断路径中
        原样保留,LLM需要完整内容时用现有read_file分页读取(零新协议)。

        归档侧媒体清洗: screenshot/images的base64体积大且归档无恢复价值,
        序列化前替换为占位标记(与_build_tool_message_content的文本清洗同语义,
        但不含image_url白名单逻辑——归档不需要)。

        降级安全: 未超阈值/沙箱不可用/写入失败/内部异常均原样返回(等价现状纯截断)。
        """
        try:
            archiver = getattr(self, "_tool_result_archiver", None)
            if not archiver:
                return result
            data = result.data
            if isinstance(data, dict) and (
                    data.get("screenshot") or data.get("images") is not None):
                data_copy = dict(data)
                if data_copy.get("screenshot"):
                    data_copy["screenshot"] = "[attached]"
                if data_copy.get("images") is not None:
                    data_copy["images"] = f"[{len(data.get('images') or [])} attached]"
                result = ToolResult(success=result.success, message=result.message, data=data_copy)

            raw_text = result.model_dump_json()
            # 截断对齐(审查Issue修复): 稀有路径(已达归档量级)才计算动态截断阈值,
            # 避免常规工具调用引入额外token计数开销; 计算失败返回None时保守归档
            dynamic_max_len = None
            try:
                dynamic_max_len = self._get_dynamic_max_len(tool_name)
            except Exception:
                dynamic_max_len = None
            archive_path = await archiver.maybe_archive(
                raw_text, tool_name, dynamic_max_len=dynamic_max_len,
            )
            if archive_path:
                # E4 Inline & Spill: 登记句柄并注入"路径+句柄+摘要+召回指引"。
                # 引用保留既有前缀标记("\n[完整结果已归档: "),_strip_archive_reference
                # 剥离逻辑与缓存写保护行为不变;登记处缺失/登记异常时退化为纯路径格式
                context_store = getattr(self, "_context_store", None)
                read_hint = pick_localized(
                    " , 可用read_file分页读取恢复",
                    " , use read_file with paging to restore",
                    active_language(),
                )
                reference = f"\n[完整结果已归档: {archive_path}{read_hint}]"
                if context_store is not None:
                    try:
                        handle = await context_store.register_spill(
                            tool_name, archive_path, raw_text,
                            step_id=getattr(self, "_step_id", ""),
                            event_id=tool_call_id,
                        )
                        record = context_store.get(handle)
                        summary = record.summary if record else ""
                        reference = (
                            f"\n[完整结果已归档: {archive_path} | handle={handle} | {summary}"
                            + pick_localized(
                                f' | 需要完整内容时调用 recall_tool_result(handle="{handle}")]',
                                f' | call recall_tool_result(handle="{handle}") when the full content is needed]',
                                active_language(),
                            )
                        )
                    except Exception as reg_err:
                        logger.debug(f"overflow handle registration raised an error (fallback to pure path reference): {reg_err}")
                result = result.model_copy(update={"message": f"{result.message}{reference}"})
        except Exception as e:
            logger.debug(f"tool [{tool_name}] oversized result pre-archive processing raised an error (skipped, non-blocking): {e}")
        return result

    @staticmethod
    def _strip_archive_reference(result: ToolResult) -> ToolResult:
        """剥离message中的归档恢复引用(缓存/去重写入前使用)

        归档路径引用随缓存副本跨会话存续时,沙箱可能已销毁(TTL错配),
        过期引用会误导后续命中会话;剥离后缓存副本回到纯业务语义,
        引用仅保留在当次会话的工具消息中(首次执行已注入)。
        """
        marker = "\n[完整结果已归档: "
        if isinstance(result.message, str) and marker in result.message:
            return result.model_copy(update={"message": result.message.split(marker, 1)[0]})
        return result

    def _pretruncate_tool_result_if_needed(self, result: ToolResult, tool_name: str) -> ToolResult:
        """高token压力下预截断工具结果

        当token压力为high/critical时,对工具结果做激进截断(保留前N字符),
        避免工具结果加入memory后触发紧急压缩,导致上下文不连贯。

        浏览器查看类工具(browser_view/navigate/restart)豁免此预截断:
        其结果含interactive_elements/ref_map等操作必需字段,暴力截断会丢弃关键数据
        导致LLM判定"empty state"无法操作(会话9309bba7根因)。
        这些工具由_truncate_browser_view_result按优先级安全截断,无需此层干预。
        """
        try:
            pressure = self._memory.predict_token_pressure(
                self._token_counter, self._context_window,
            )
            if pressure["pressure_level"] not in ("high", "critical"):
                return result

            if not result.data:
                return result

            # 浏览器查看类工具豁免: 其结果由_truncate_browser_view_result按优先级安全截断,
            # 暴力预截断会破坏JSON结构并丢弃interactive_elements/ref_map等操作必需字段
            from app.domain.memory.models.memory import _BROWSER_VIEW_TOOLS
            if tool_name in _BROWSER_VIEW_TOOLS:
                return result

            data_str = result.model_dump_json()
            if len(data_str) <= _HIGH_PRESSURE_TRUNCATE_MAX:
                return result

            logger.info(
                f"Agent[{self.name}] token pressure {pressure['pressure_level']}, "
                f"pre-truncating tool [{tool_name}] result: {len(data_str)} -> {_HIGH_PRESSURE_TRUNCATE_MAX} chars"
            )
            truncated = data_str[:_HIGH_PRESSURE_TRUNCATE_MAX]
            # 尝试闭合JSON,保留结构标记
            if truncated.endswith('}'):
                pass
            else:
                truncated += '...,"_truncated": true}'
            try:
                truncated_data = json.loads(truncated)
                return ToolResult(
                    success=result.success,
                    message=result.message,
                    data=truncated_data.get("data", {}),
                )
            except Exception:
                return result
        except Exception:
            return result

    def _get_dynamic_max_len(self, function_name: str) -> Optional[int]:
        """计算基于剩余token预算的动态截断阈值(会话7720e91d根因修复)

        页面快照遵循"只在当前会话临时存在"原则: 旧快照由evict_browser_view_content驱逐,
        当前快照是LLM决策唯一依据。上下文充足时向上扩展阈值,让LLM看到完整页面元素;
        上下文紧张时向下缩减,保障会话不溢出。

        Returns:
            动态max_len(token_counter不可用时返回None,由调用方降级为静态阈值)
        """
        if not self._token_counter or self._context_window <= 0 or not self._memory:
            return None
        try:
            standard_len = Memory._get_standard_max_len(function_name)
            current_tokens = self._token_counter.count_messages(self._memory.get_messages())
            remaining_ratio = 1.0 - (current_tokens / self._context_window)

            if remaining_ratio < 0.2:
                return standard_len // 4  # 紧张: 1/4阈值
            elif remaining_ratio < 0.5:
                return standard_len // 2  # 正常: 1/2阈值
            elif remaining_ratio > 0.7:
                return int(standard_len * 2.0)  # 充足: 2倍阈值
            elif remaining_ratio > 0.5:
                return int(standard_len * 1.5)  # 较充足: 1.5倍阈值
            return standard_len
        except Exception:
            return None


    async def _invoke_tool(
            self, tool: BaseTool, tool_name: str, arguments: Dict[str, Any],
            tool_call_id: str = "") -> ToolResult:
        """调用工具,支持幂等工具结果缓存与幂等写操作调用去重

        缓存与去重策略:
        - 幂等查询工具: 命中 IToolResultCache 缓存,跳过实际调用(白名单机制)
        - 幂等写操作工具: 命中 IIdempotentToolRegistry 去重,返回上次调用结果(避免重复发起)
        - 缓存 key 包含 session_id+tool_name+sorted_args,会话级隔离
        - 缓存读写异常静默降级,不阻塞主流程
        - 失败结果不缓存/去重,避免脏数据持续命中

        浏览器工具降级重试(1次): 浏览器操作已内置超时保护,重试会叠加超时导致阻塞时间倍增。
        其他工具保持默认重试次数。
        高token压力下对工具结果做预截断,避免加入memory后触发紧急压缩。
        """
        cached = await self._read_tool_cache(tool_name, arguments)
        if cached is not None:
            return cached
        deduped = await self._read_idempotent_tool_result(tool_name, arguments)
        if deduped is not None:
            return deduped
        return await self._execute_tool_with_retries(tool, tool_name, arguments, tool_call_id)

    async def _read_tool_cache(
            self, tool_name: str, arguments: Dict[str, Any],
    ) -> Optional[ToolResult]:
        """读取工具结果缓存（白名单命中返回缓存结果，失败静默降级）"""
        # 工具结果缓存: 命中检查(仅白名单工具)
        if self._tool_cache and self._tool_cache.is_cacheable(tool_name, arguments):
            try:
                cached = await self._tool_cache.get(self._session_id, tool_name, arguments)
                if cached is not None:
                    logger.info(f"Agent[{self.name}] tool [{tool_name}] cache hit, skipping actual call")
                    # 可观测性: 缓存命中埋点
                    if self._metrics:
                        self._metrics.increment("tool_cache_hit_count")
                    return cached
            except Exception as e:
                logger.warning(f"tool [{tool_name}] cache read raised an error, falling back to actual call: {e}")
            # 可观测性: 缓存未命中埋点(仅白名单工具可走此路径)
            if self._metrics:
                self._metrics.increment("tool_cache_miss_count")
        return None

    async def _read_idempotent_tool_result(
            self, tool_name: str, arguments: Dict[str, Any],
    ) -> Optional[ToolResult]:
        """读取幂等写操作去重结果（命中返回附加提示的副本，异常降级）"""
        # 幂等工具调用去重: 命中检查(仅配置的幂等写操作工具)
        # 防止LLM在长会话中重复发起相同参数的幂等写操作(如异步任务发起)
        if self._idempotent_registry and self._idempotent_registry.is_dedupable(tool_name, arguments):
            try:
                dedup_result = await self._idempotent_registry.get(self._session_id, tool_name, arguments)
                if dedup_result is not None:
                    logger.info(f"Agent[{self.name}] tool [{tool_name}] idempotent dedup hit, returning previous call result")
                    # 在message中追加去重提示,引导LLM基于已有结果继续处理
                    dedup_msg = dedup_result.message or ""
                    hint = pick_localized(
                        "[系统提示] 该工具调用已在本次会话中执行过,已返回上次的结果。请勿重复发起,应基于已有结果继续处理(如查询任务状态或复用已生成的文件)。",
                        "[System hint] This tool call has already been executed in this session; the previous result is returned. Do not call it again; continue from the existing result (for example, query the task status or reuse the generated files).",
                        active_language(),
                    )
                    dedup_result = dedup_result.model_copy()
                    dedup_result.message = f"{dedup_msg}\n{hint}" if dedup_msg else hint
                    # 可观测性: 幂等去重命中埋点
                    if self._metrics:
                        self._metrics.increment("tool_idempotent_dedup_count")
                    return dedup_result
            except Exception as e:
                logger.warning(f"tool [{tool_name}] idempotent dedup read raised an error, falling back to actual call: {e}")
        return None

    async def _execute_tool_with_retries(
            self, tool: BaseTool, tool_name: str, arguments: Dict[str, Any],
            tool_call_id: str = "",
    ) -> ToolResult:
        """按工具类型决定重试次数并执行，成功进入后处理，失败重试或返回错误结果"""
        # 浏览器工具重试1次(超时已包含容错),其他工具重试max_retries次
        is_browser_tool = tool_name.startswith("browser_")
        max_retries = 1 if is_browser_tool else self._agent_config.max_retries

        err = ""
        for attempt in range(max_retries):
            try:
                result = await tool.invoke(tool_name, **arguments)
                return await self._postprocess_tool_result(result, tool_name, arguments, tool_call_id)
            except Exception as e:
                err = str(e)
                logger.exception(f"error calling tool [{tool_name}] (attempt {attempt + 1}): {str(e)}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(self._retry_interval)
                    continue

        return ToolResult(success=False, message=err)

    async def _postprocess_tool_result(
            self, result: ToolResult, tool_name: str, arguments: Dict[str, Any],
            tool_call_id: str = "",
    ) -> ToolResult:
        """工具成功结果后处理：归档、预截断、缓存/去重写入、指标与预算观测"""
        # 超长结果外置归档(截断管线之前落盘完整原文,message留恢复引用;
        # 归档失败/未超阈值降级为纯截断现状,不影响主链路)
        # getattr防御: 绕过__init__构造的测试实例(项目既有惯例)无该属性时跳过
        archiver = getattr(self, "_tool_result_archiver", None)
        if result.success and archiver:
            result = await self._archive_tool_result_if_oversized(
                result, tool_name, tool_call_id=tool_call_id,
            )

        # 高token压力下预截断工具结果
        if result.success and self._memory and self._token_counter:
            result = self._pretruncate_tool_result_if_needed(result, tool_name)

        # 工具结果缓存: 成功结果写入(仅白名单工具,失败结果不缓存避免脏数据)
        # 归档引用剥离: 缓存副本跨会话存续而沙箱有TTL,过期引用会误导命中会话
        if result.success and self._tool_cache and self._tool_cache.is_cacheable(tool_name, arguments):
            await self._write_tool_cache(tool_name, arguments, result)

        # 幂等工具调用去重: 成功结果写入注册表(仅配置的幂等写操作工具)
        # 记录本次调用结果,后续相同参数调用直接返回此结果(引用同理剥离)
        if result.success and self._idempotent_registry and self._idempotent_registry.is_dedupable(tool_name, arguments):
            await self._write_idempotent_result(tool_name, arguments, result)

        if result.success:
            self._record_tool_success_metrics(result, tool_name, arguments)
            self._observe_tool_budget(tool_name)
        return result

    async def _write_tool_cache(
            self, tool_name: str, arguments: Dict[str, Any], result: ToolResult,
    ) -> None:
        """写入工具结果缓存（剥离归档引用，异常静默跳过）"""
        try:
            await self._tool_cache.set(
                self._session_id, tool_name, arguments,
                self._strip_archive_reference(result),
            )
        except Exception as e:
            logger.warning(f"tool [{tool_name}] cache write raised an error, skipped: {e}")

    async def _write_idempotent_result(
            self, tool_name: str, arguments: Dict[str, Any], result: ToolResult,
    ) -> None:
        """写入幂等工具调用去重注册表（剥离归档引用，异常静默跳过）"""
        try:
            await self._idempotent_registry.set(
                self._session_id, tool_name, arguments,
                self._strip_archive_reference(result),
            )
        except Exception as e:
            logger.warning(f"tool [{tool_name}] idempotent dedup write raised an error, skipped: {e}")

    def _record_tool_success_metrics(
            self, result: ToolResult, tool_name: str, arguments: Dict[str, Any],
    ) -> None:
        """工具成功调用指标埋点（含 MCP/shell_execute 分桶与 shell 画像）"""
        if not self._metrics:
            return
        self._metrics.increment("tool_call_count")
        if tool_name.startswith("mcp_"):
            self._metrics.increment("mcp_call_count")
        # Batch 39 / 方向4: shell_execute 调用次数分桶指标
        # 观测脚本合并引导是否生效(shell_execute_count 应随合并引导降低)
        if tool_name == "shell_execute":
            self._metrics.increment("shell_execute_count")
            # Batch 40 / 方向3: shell 调用画像记录(量化合并引导效果)
            if self._shell_profiler:
                cmd = arguments.get("command", "")
                self._shell_profiler.record(cmd, success=result.success)

    def _observe_tool_budget(self, tool_name: str) -> None:
        """工具执行后的预算告警与超限事件消费（异常静默降级）"""
        # Batch 39 / 方向3: 预算观测 — 75%告警 + 超限事件消费 + 策略切换追踪
        # 修复 check_and_warn 断链: 原定义但从未调用,现统一在工具执行后调用
        if not self._budget_tracker:
            return
        try:
            self._budget_tracker.check_and_warn(tool_name, self._metrics)
            self._observe_budget_exceeded(tool_name)
        except Exception as e:
            logger.debug(f"budget observation raised an error (fallback ignored): {e}")
