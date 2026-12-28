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

"""Planner→ReAct 流程：任务状态、轮次交付物与兜底摘要。

负责任务工作笔记持久化/注入、阶段切换压缩与状态块重建、轮次文件基线、
沙箱交付物扫描与校验以及 summarize 失败兜底文案构造。
"""
import logging
import time
from typing import List, Optional

from app.core.features import is_task_notes_enabled
from app.domain.agents.delivery.deliverable_validator import evaluate_final_message
from app.domain.agents.orchestration.planner_react_flow_constants import (
    _DEFAULT_FILE_PRESENTATION,
    _ROUND_SCOPE_KEY_PREFIX,
    _ROUND_SCOPE_TTL_SECONDS,
    _SANDBOX_SCAN_MAX_FILES,
)
from app.domain.files.services.presentation import DeliveryValidationResult
from app.domain.memory.models.memory_config import load_context_state_block_config
from app.domain.ports.sandbox.contract import (
    DELIVERABLE_SCAN_EXTENSIONS,
    DELIVERABLE_SCAN_GLOB_PATTERNS,
    INTERMEDIATE_PATH_PREFIXES,
    SANDBOX_WORKDIR,
    is_user_upload_path,
)
from app.domain.sessions.context.state_block import build_state_block, is_state_block
from app.domain.sessions.context.task_notes import (
    build_task_state,
    enforce_byte_cap,
    render_task_notes,
)
from app.domain.sessions.models.plan import ExecutionStatus

logger = logging.getLogger(__name__)


class PlannerFlowStateMixin:
    """Planner→ReAct 流程的任务状态与交付物职责"""

    async def _persist_task_state(self) -> bool:
        """U5: 阶段切换/压缩前写入任务工作笔记（默认关闭=不读不写）

        写入 sessions.memories[agent].task_state（JSONB 合并更新，无迁移）。
        同一阶段只写一次，避免每步重复落库。
        """
        if not is_task_notes_enabled() or self.plan is None:
            return False
        phase = getattr(self.status, "name", "")
        if self._task_notes_written_phase == phase:
            return False
        memory = getattr(self.react, "_memory", None)
        if memory is None:
            return False
        # 轮次取持久化笔记的历史值+1（flow 实例每轮重建，进程内计数不可靠）
        previous = getattr(memory, "task_state", None)
        previous_round = int(previous.get("round") or 0) if isinstance(previous, dict) else 0
        round_no = max(previous_round + 1, self._task_notes_round)
        state = enforce_byte_cap(build_task_state(
            self.plan, phase=phase, round_no=round_no,
        ))
        memory.task_state = state
        memory._dirty = True
        self._task_notes_written_phase = phase
        try:
            async with self._uow_factory() as uow:
                await uow.session.save_memory(self._session_id, self.react.name, memory)
            memory.mark_clean()
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] failed to persist task notes (still effective in this replica): {e}")
        logger.info(
            "task_notes_write session=%s phase=%s round=%s done=%d next=%d truncated=%s",
            self._session_id, phase, round_no,
            len(state.get("done") or []), len(state.get("next") or []),
            state.get("truncated", False),
        )
        return True

    async def _read_task_state(self) -> dict:
        """U5: 从会话记忆读取任务笔记（读不到按无笔记继续）"""
        if not is_task_notes_enabled():
            return {}
        try:
            async with self._uow_factory() as uow:
                memory = await uow.session.get_memory(self._session_id, self.react.name)
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] failed to read task notes (continuing without notes): {e}")
            return {}
        state = getattr(memory, "task_state", None)
        return state if isinstance(state, dict) and state else {}

    async def _inject_task_notes(self) -> str:
        """U5: 每轮首步把笔记注入 Planner 提示（替换上一轮块，不逐轮堆叠）"""
        if not is_task_notes_enabled():
            return ""
        state = await self._read_task_state()
        block = render_task_notes(state)
        if not block:
            return ""
        prompt = getattr(self.planner, "_system_prompt", "") or ""
        if self._task_notes_block:
            prompt = prompt.replace(self._task_notes_block, "")
        self.planner._system_prompt = f"{prompt.rstrip()}\n\n{block}"
        self._task_notes_block = block
        logger.info(
            "task_notes_read session=%s round=%s goal=%s next=%s",
            self._session_id, state.get("round"), state.get("goal"),
            state.get("next") or [],
        )
        return block

    async def _compress_on_phase_switch(self) -> bool:
        """U4: 阶段切换时压缩上下文并重建状态块（默认关闭）

        - 开关关闭：直接返回 False（零压缩、零注入，与现状逐行为一致）；
        - 开关开启：先压缩一次 ReAct 记忆，再把 ≤8000 字符的状态块插到
          系统提示之后（phase/goal/pending/last event + 溢出句柄摘要）；
        - 压缩或重建失败只告警：保留原上下文继续总结，不阻断交付；
        - 每轮最多执行一次（_phase_switch_compressed 在 invoke 入口重置）。
        """
        if getattr(self, "_phase_switch_compressed", False):
            return False
        cfg = load_context_state_block_config()
        if not cfg.enabled:
            return False
        self._phase_switch_compressed = True
        try:
            await self.react.compact_memory()
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] phase-switch compression failed (keeping original context): {e}")
            return False

        try:
            memory = getattr(self.react, "_memory", None)
            if memory is None:
                return False
            block = build_state_block(
                phase=getattr(self.status, "name", str(self.status)),
                goal=self._state_block_goal(),
                pending=self._state_block_pending(),
                last_event=self._state_block_last_event(),
                spill_records=self._state_block_spill_records(),
                max_chars=cfg.max_chars,
            )
            messages = [m for m in memory.messages if not is_state_block(m)]
            messages.insert(1 if messages else 0, {"role": "system", "content": block})
            memory.messages = messages
            memory.metrics.message_count = len(messages)
            memory._dirty = True
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] state block rebuild failed (keeping original context): {e}")
            return False

        try:
            async with self._uow_factory() as uow:
                await uow.session.save_memory(self._session_id, self.react.name, memory)
            memory.mark_clean()
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] failed to persist state block (still effective in this replica): {e}")
        logger.info(
            "Session [%s] phase-switch compression complete: phase=%s state block=%d chars spill handles=%d",
            self._session_id, getattr(self.status, "name", ""), len(block),
            len(self._state_block_spill_records()),
        )
        return True

    def _state_block_goal(self) -> str:
        """状态块目标：优先计划目标，缺失时回退标题"""
        if self.plan is None:
            return ""
        return getattr(self.plan, "goal", "") or getattr(self.plan, "title", "") or ""

    def _state_block_pending(self) -> List[str]:
        """状态块未完成项：未完成步骤的序号与描述"""
        if self.plan is None:
            return []
        return [
            f"第{index}步 {step.description}"
            for index, step in enumerate(self.plan.steps, 1) if not step.done
        ]

    def _state_block_last_event(self) -> str:
        """状态块最近事件：最后一个已完成步骤及其结果摘要"""
        if self.plan is None:
            return ""
        for index, step in reversed(list(enumerate(self.plan.steps, 1))):
            if step.done:
                result = (step.result or "").strip()
                return f"第{index}步完成：{step.description} → {result[:160]}"
        return ""

    def _state_block_spill_records(self) -> List:
        """状态块溢出句柄：ContextStore 本地登记（无登记处时为空）"""
        store = getattr(self.react, "_context_store", None)
        if store is None:
            return []
        try:
            return store.list_records()
        except Exception as e:
            logger.debug(f"Session [{self._session_id}] overflow handle read raised an error (skipped): {e}")
            return []

    def _round_scope_key(self) -> str:
        """轮次基线Redis键(会话级)"""
        return f"{_ROUND_SCOPE_KEY_PREFIX}{self._session_id}"

    async def _mark_round_start(self) -> None:
        """记录本轮起点时间戳(沙箱侧时间, 无跨机时钟偏差)

        写入Redis供续接/多副本读取; Redis不可用时仅保留进程内基线。
        失败静默, 不阻断主流程(最坏情形回退全量扫描)。
        """
        ts: Optional[float] = None
        try:
            result = await self._sandbox.exec_command(
                self._session_id, SANDBOX_WORKDIR, "date +%s", timeout=10,
            )
            if result and result.success and isinstance(result.data, dict):
                raw = (result.data.get("output") or "").strip()
                ts = float(raw) if raw else None
        except Exception as e:
            logger.debug(f"Session [{self._session_id}] failed to get sandbox time (fallback to local time): {e}")
        if ts is None:
            ts = time.time()
        self._round_scope_ts = ts
        try:
            from app.domain.ports.runtime.providers import get_redis

            await get_redis().client.set(
                self._round_scope_key(), str(ts), ex=_ROUND_SCOPE_TTL_SECONDS,
            )
        except Exception as e:
            logger.debug(f"Session [{self._session_id}] failed to write round baseline to Redis (using in-process baseline): {e}")

    async def _read_round_scope_ts(self) -> Optional[float]:
        """读取本轮起点时间戳(Redis优先, 进程内基线兜底)"""
        try:
            from app.domain.ports.runtime.providers import get_redis

            raw = await get_redis().client.get(self._round_scope_key())
            if raw:
                value = float(raw)
                self._round_scope_ts = value
                return value
        except Exception as e:
            logger.debug(f"Session [{self._session_id}] failed to read round baseline from Redis (using in-process baseline): {e}")
        return getattr(self, "_round_scope_ts", None)

    async def _find_round_deliverables(
        self, round_ts: float,
    ) -> Optional[list[str]]:
        """按本轮起点时间戳扫描新增/更新的交付物

        使用 find -newermt 以轮次起点为界, 旧轮遗留文件(含同路径文件本轮
        未重写)都不计入; 本轮重新生成覆盖同名文件的场景仍能正确纳入。

        Args:
            round_ts: 本轮起点时间戳(沙箱侧时间)

        Returns:
            路径列表; 扫描失败返回None(调用方降级为全量扫描)
        """
        name_clauses = " -o ".join(
            f"-name '*{ext}'" for ext in DELIVERABLE_SCAN_EXTENSIONS
        )
        command = (
            f"find {SANDBOX_WORKDIR} -maxdepth 1 -type f -newermt '@{round_ts}' "
            f"\\( {name_clauses} \\) 2>/dev/null"
        )
        try:
            result = await self._sandbox.exec_command(
                self._session_id, SANDBOX_WORKDIR, command, timeout=30,
            )
        except Exception as e:
            logger.debug(f"Session [{self._session_id}] round baseline scan failed (fallback to full scan): {e}")
            return None
        if not result or not result.success or not isinstance(result.data, dict):
            return None
        output = result.data.get("output")
        if not isinstance(output, str):
            return None
        seen: set = set()
        deliverables: list[str] = []
        for line in output.splitlines():
            path = line.strip()
            if not path or path in seen:
                continue
            if any(path.startswith(p) for p in INTERMEDIATE_PATH_PREFIXES):
                continue
            if is_user_upload_path(path):
                continue
            seen.add(path)
            deliverables.append(path)
            if len(deliverables) >= _SANDBOX_SCAN_MAX_FILES:
                break
        return deliverables

    async def _scan_sandbox_deliverables(self) -> tuple[list[str], bool]:
        """主动扫描沙箱交付物(批次45 )

        不依赖 LLM 声明(attachments)或 step.result 文本,直接以沙箱文件系统为真相源。
        优先按本轮基线标记扫描(只含本轮新增/更新文件), 标记不可用时降级全量扫描。
        扫描范围包含 .md/.txt(文本格式同样是合法交付物); workspace/tmp 路径由
        中间产物前缀过滤, 因此只识别根目录下的文本交付物。

        触发场景: SUMMARIZING 阶段 session.files 为空时(文件同步断裂兜底)。
        异常容错: 单个glob失败降级跳过;整体异常返回空(不阻塞summarize)。

        Returns:
            (去重后的交付物沙箱路径列表, 是否已按本轮基线过滤)
            第二个返回值用于调用方判断是否可用扫描结果替换全量会话文件列表,
            防止上一轮交付物串入本轮(本轮未生成文件时不应显示旧文件)
        """
        round_ts = await self._read_round_scope_ts()
        if round_ts is not None:
            round_paths = await self._find_round_deliverables(round_ts)
            if round_paths is not None:
                return round_paths, True

        seen: set = set()
        deliverables: list[str] = []
        try:
            for pattern in DELIVERABLE_SCAN_GLOB_PATTERNS:
                try:
                    result = await self._sandbox.find_files(SANDBOX_WORKDIR, pattern)
                except Exception as e:
                    logger.debug(f"Session [{self._session_id}] sandbox scan glob [{pattern}] failed, skipped: {e}")
                    continue
                if not result or not result.success or not result.data:
                    continue
                # find_files 返回 data 为文件路径列表
                paths = result.data if isinstance(result.data, list) else []
                for path in paths:
                    if not isinstance(path, str) or path in seen:
                        continue
                    # 过滤中间产物路径与用户上传原件(上传原件非AI交付物)
                    if any(path.startswith(p) for p in INTERMEDIATE_PATH_PREFIXES):
                        continue
                    if is_user_upload_path(path):
                        continue
                    seen.add(path)
                    deliverables.append(path)
                    if len(deliverables) >= _SANDBOX_SCAN_MAX_FILES:
                        return deliverables, False
        except Exception as e:
            logger.warning(f"Session [{self._session_id}] sandbox deliverable scan failed entirely (fallback to empty): {e}")
            return [], False
        return deliverables, False

    async def _get_session_file_paths(self) -> list[str]:
        """查询session.files获取所有已生成文件的沙箱路径列表

        过滤用户上传原件(会话21503702实锤): session.files含upload目录下的
        用户原件,混入known_files后会被summarize附件合并稀释最终交付列表。
        """
        try:
            async with self._uow_factory() as uow:
                session = await uow.session.get_by_id(self._session_id)
            if not session or not session.files:
                return []
            return [
                f.filepath for f in session.files
                if f.filepath and not is_user_upload_path(f.filepath)
            ]
        except Exception as e:
            logger.warning(f"Failed to query session file paths: {e}")
            return []

    async def _get_relevant_files(self, all_files: list[str]) -> list[str]:
        """筛选交付物文件(: 委托给FilePresentationService.select_deliverable_files)

        设计理念(参考5b54ddc): 信任LLM,代码层仅做类型过滤+截断,
        交付质量完全由提示词优化驱动,不引入评分或分组等复杂逻辑。

        策略:
        1. 类型过滤: 排除excluded_extensions中的临时文件(.tmp/.log等)
        2. 截断: 超过max_deliverable_files时取最近N个(按列表末尾)

        实际逻辑委托给FilePresentationService.select_deliverable_files,
        调用点保持不变;未注入file_presentation的测试实例使用模块级默认实例兜底。
        """
        file_presentation = getattr(self, '_file_presentation', None) or _DEFAULT_FILE_PRESENTATION
        return file_presentation.select_deliverable_files(all_files)

    @staticmethod
    def _filter_html_from_auto_fill(filepaths: list[str]) -> list[str]:
        """HTML自动填充安全网: HTML文件仅在LLM显式声明时交付,不自动填充

        防止浏览器操作/web_search等任务中生成的HTML中间产物(如保存的网页)被
        自动填充为交付物。HTML文件作为合法交付物时应由LLM在summarize中显式声明,
        而非由自动填充逻辑兜底交付。

        策略:
        - 优先返回非HTML文件列表(确保常规交付物优先自动填充)
        - 当文件列表全部为HTML时(用户明确要求HTML交付物场景),返回原列表
          避免因安全网导致0附件结束会话

        Args:
            filepaths: 待自动填充的文件路径列表

        Returns:
            过滤HTML后的文件路径列表(全为HTML时返回原列表)
        """
        non_html = [fp for fp in filepaths if not fp.lower().endswith((".html", ".htm"))]
        return non_html if non_html else filepaths

    async def _validate_deliverables(self, declared_attachments: list[str]) -> DeliveryValidationResult:
        """交付物交付前校验清单()

        委托给FilePresentationService.validate_deliverables,对LLM声明的attachments
        进行完整性/空文件/重复/过程文件/临时文件五项校验,产出量化指标(命中率/过滤率)。

        异常容错: 读取session.files失败时返回原始声明(不剔除),保证不阻塞summarize主流程。
        设计原则: 校验为增强项,不应阻塞交付链路;异常时降级为"全部声明有效"。

        Args:
            declared_attachments: 待校验的附件路径列表(通常来自_get_relevant_files筛选结果)

        Returns:
            DeliveryValidationResult: 校验结果(含有效附件列表+过滤统计+命中率)
        """
        # 读取session.files获取File对象列表(含size/sync_status,用于完整性/空文件校验)
        try:
            async with self._uow_factory() as uow:
                session = await uow.session.get_by_id(self._session_id)
            session_files = session.files if (session and session.files) else []
        except Exception as e:
            logger.warning(
                f"Session [{self._session_id}] failed to read session.files for delivery validation, skipping validation (fallback to all valid): {e}"
            )
            return DeliveryValidationResult(
                valid_attachments=list(declared_attachments),
                total_declared=len(declared_attachments),
                total_valid=len(declared_attachments),
            )
        return self._file_presentation.validate_deliverables(declared_attachments, session_files)

    def _build_fallback_summary(self) -> str:
        """summarize失败时的兜底交付 - 简化版

        策略: 直接列出已完成步骤的result，不做Markdown拼接
        (信任步骤result本身已是LLM生成的结构化文本)。

        命令样判废(会话9843490e实锤): 步骤结果JSON解析降级时step.result为
        LLM原文(react.py降级窗口2000字符),命令漂移输出会经兜底再次直达用户,
        命中looks_like_shell_command时改用通用文案,附件仍完整交付。
        """
        if not self.plan or not self.plan.steps:
            return "任务已执行完成，AI模型汇总遇到异常。请查看执行步骤与生成的文件。"

        completed = [s for s in self.plan.steps
                     if s.status == ExecutionStatus.COMPLETED and s.success and s.result]
        if not completed:
            return "任务已执行完成，AI模型汇总遇到异常。请查看执行步骤与生成的文件。"

        # 简单拼接: 最后一步result + 文件交付提示
        # 交付验收(与react.summarize同一入口): 清洗heredoc命令段后验收,
        # 判废(空文本/短命令/命令污染/超长内联脚本)改用通用文案,
        # 附件仍完整交付;观测信号仅上报指标不拦截。
        last = completed[-1]
        last_result, verdict = evaluate_final_message(last.result, stage="fallback")
        if not verdict.accepted:
            logger.warning(
                f"Fallback summary last-step result rejected (reason={verdict.reason}), using generic text: {last.result[:120]}"
            )
            parts = ["任务已执行完成，AI模型汇总遇到异常。请查看执行步骤与生成的文件。"]
        else:
            parts = [last_result.strip()]
        if len(completed) > 1:
            parts.append(f"\n\n(共完成{len(completed)}个步骤)")
        parts.append("\n\n请查看本次会话生成的文件附件获取完整交付内容。")
        return "\n".join(parts)
