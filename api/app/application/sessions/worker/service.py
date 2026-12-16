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

"""S1 Coordinator-Worker: Worker派生会话服务

Worker = 派生会话(parent_session_id标记),复用既有chat管道执行——
事件持久化/交付验证/未读数/沙箱管理全链路与定时任务后台消费同机制,
天然获得三重隔离(独立session_events流/独立沙箱/独立工具预算tracker)与
Watchdog/Q3审批等既有治理能力。

职责: 派生会话创建(标题/parent标记/配额豁免) → 消费chat流至终态
(超时停止/失败分类) → 终态摘要构建(最终消息+交付物清单)回流Coordinator。
"""
import asyncio
import logging
import time
from typing import Any, Callable, Dict, List, Optional

from app.core.features import is_reply_language_enabled
from app.core.metrics import observe_worker_session
from app.domain.agents.language import pick_localized, resolve_working_language
from app.domain.sessions.models.event import ErrorEvent, MessageEvent
from app.domain.sessions.models.session import Session

logger = logging.getLogger(__name__)

# Worker终态摘要中最终消息的截断长度(防长答案膨胀Coordinator上下文)
_SUMMARY_MAX_CHARS = 2000

# 等待期间进度心跳最小间隔(秒)——Worker事件到达频率不定,按墙钟节流
_PROGRESS_INTERVAL_SECONDS = 30.0


def build_worker_report(
        instruction: str,
        success: bool,
        summary: str,
        files: List[Dict[str, Any]],
        session_id: str,
        language: str | None = None,
) -> str:
    """构建Worker终态结构化汇报(注入Coordinator上下文的摘要文本)

    格式契约: 状态行 + 摘要正文 + 交付物清单;失败时明示原因与"未完成"语义,
    供Coordinator LLM决策重试/接管/降级(方案: 失败传播不阻断主会话)。
    files项含parent_path时标注已复制到主沙箱的路径(Coordinator可直接访问)。

    Args:
        instruction: 指令文本
        success: 成功
        summary: 摘要
        files: 文件列表
        session_id: 会话 ID
        language: 工作语言;``None``(开关关闭)保持中文原样
    """
    status_line = pick_localized("✓ 完成", "✓ completed", language) if success \
        else pick_localized("✗ 失败", "✗ failed", language)
    report = f"[Worker{status_line}] {instruction[:80]}\n{summary[:_SUMMARY_MAX_CHARS]}"
    if files:
        file_lines = []
        for f in files:
            if not f.get("filename"):
                continue
            copied = f.get("parent_path")
            if copied:
                if language is None or language == "zh":
                    file_lines.append(
                        f"- {f['filename']}(已复制到主沙箱: {copied},可直接读取/整合)"
                    )
                else:
                    file_lines.append(
                        f"- {f['filename']} (copied to the parent sandbox: {copied}; "
                        "readable and ready to integrate)"
                    )
            else:
                if language is None or language == "zh":
                    file_lines.append(
                        f"- {f['filename']}(已同步OSS, key={f.get('key', '')})"
                    )
                else:
                    file_lines.append(
                        f"- {f['filename']} (synced to OSS, key={f.get('key', '')})"
                    )
        if file_lines:
            report += pick_localized("\n交付物:\n", "\nDeliverables:\n", language) + \
                "\n".join(file_lines)
    if not success:
        report += pick_localized(
            "\n(该子任务未完成,请基于失败原因决策: 重试委派/主会话接管/调整方案)",
            "\n(This subtask is incomplete. Decide based on the failure reason: "
            "retry the delegation, take over in the main session, or adjust the plan.)",
            language,
        )
    report += pick_localized(
        f"\n(Worker会话ID: {session_id})",
        f"\n(Worker session ID: {session_id})",
        language,
    )
    return report


class WorkerSessionService:
    """Worker派生会话服务(单例,经service_dependencies惰性构建)"""

    def __init__(self, uow_factory, session_service, agent_service, file_storage=None) -> None:
        self._uow_factory = uow_factory
        self._session_service = session_service
        self._agent_service = agent_service
        # 文件回流存储通道(可选,None时跳过回流仅返回OSS清单——摘要兜底)
        self._file_storage = file_storage

    async def spawn_worker(
            self,
            parent_session_id: str,
            user_id: str,
            instruction: str,
            timeout_seconds: int,
            progress: Optional[Callable[[str], Any]] = None,
            parent_sandbox=None,
            child_budgets: Optional[Dict[str, int]] = None,
            bot_id: Optional[str] = None,
            bot_version_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """派生单个Worker会话并同步等待终态(工具调用语义,异常不外抛)

        Args:
            parent_sandbox: 主会话(Coordinator)沙箱(可选,注入时Worker已同步
                交付物回流复制到主沙箱,Coordinator LLM可直接访问整合)
            child_budgets: S1子预算(从父会话剩余额度切分,空=Worker用默认预算)
            bot_id/bot_version_id: U4 群成员 Bot(绑定到Worker会话,执行期按该
                成员固定版本人设运行;None=现状,与既有Worker行为逐字节一致)

        Returns:
            {success, summary(结构化汇报), files, session_id}——失败时success=False,
            summary含失败原因(超时/执行错误/会话创建失败)
        """
        observe_worker_session("spawned")
        # Worker汇报与进度文案跟随委派指令语言(开关关闭时为None,保持中文原文)
        language = resolve_working_language(instruction) if is_reply_language_enabled() else None
        try:
            worker_session = await self._create_worker_session(
                parent_session_id, user_id, instruction,
                bot_id=bot_id, bot_version_id=bot_version_id,
            )
        except Exception as e:
            logger.warning(f"Worker session creation failed (parent session[{parent_session_id}]): {e}")
            return {
                "success": False,
                "summary": pick_localized(
                    f"Worker会话创建失败: {e}",
                    f"Failed to create the worker session: {e}",
                    language,
                ),
                "files": [],
                "session_id": "",
            }
        session_id = worker_session.id
        # S1子预算: 登记到AgentService(本副本内存),Worker本轮chat据此覆盖工具预算
        apply_budgets = getattr(self._agent_service, "set_session_tool_budgets", None)
        clear_budgets = getattr(self._agent_service, "clear_session_tool_budgets", None)
        if child_budgets and callable(apply_budgets):
            apply_budgets(session_id, child_budgets)
        # U6 群成员共享上下文: 从父群 session_events 投影一次，只进本轮提示词；
        # 不复制事件、不写入 Worker 私有记忆（私有记忆以父群会话为锚点分域）
        apply_shared = getattr(self._agent_service, "set_session_shared_context", None)
        clear_shared = getattr(self._agent_service, "clear_session_shared_context", None)
        if callable(apply_shared):
            from app.application.bots.group.service import (
                load_group_shared_context_for_session,
            )

            try:
                shared_block = await load_group_shared_context_for_session(
                    self._uow_factory, parent_session_id,
                )
            except Exception as e:
                logger.warning(f"parent group[{parent_session_id}] shared context projection failed: {e}")
                shared_block = ""
            if shared_block:
                apply_shared(session_id, shared_block)
        try:
            summary_text, success = await asyncio.wait_for(
                self._run_worker_chat(session_id, instruction, progress, language),
                timeout=timeout_seconds,
            )
            event = "completed" if success else "failed"
        except asyncio.TimeoutError:
            logger.warning(
                f"Worker session[{session_id}] execution timed out ({timeout_seconds}s), stopping session"
            )
            await self._stop_worker_session(session_id)
            event = "timeout"
            summary_text = pick_localized(
                f"Worker执行超时({timeout_seconds}秒),会话已停止",
                f"Worker execution timed out after {timeout_seconds}s; the session was stopped",
                language,
            )
            success = False
        except asyncio.CancelledError:
            # 主会话取消传播: 停止Worker防孤儿会话空转后重抛
            await self._stop_worker_session(session_id)
            observe_worker_session("failed")
            raise
        finally:
            # 子预算仅作用于Worker本轮执行,终态/超时/取消后立即撤销
            if child_budgets and callable(clear_budgets):
                clear_budgets(session_id)
            if callable(clear_shared):
                clear_shared(session_id)
        observe_worker_session(event)

        files = await self._collect_worker_files(session_id)
        # 文件级回流: Worker交付物复制进主会话沙箱(成功项标注parent_path)
        if success and parent_sandbox is not None:
            files = await self._ingest_files_to_parent(files, parent_sandbox)
        return {
            "success": success,
            "summary": build_worker_report(
                instruction, success, summary_text, files, session_id, language,
            ),
            "files": files,
            "session_id": session_id,
        }

    async def _create_worker_session(
            self,
            parent_session_id: str,
            user_id: str,
            instruction: str,
            bot_id: Optional[str] = None,
            bot_version_id: Optional[str] = None,
    ) -> Session:
        """创建Worker派生会话(parent标记+标题摘要+配额豁免)

        U4: 指定 bot_id/bot_version_id 时绑定群成员 Bot,执行期由
        `load_session_profile` 自然解析成员人设,无需改动 Runner 内部。
        """
        create_kwargs = {
            "user_id": user_id,
            "parent_session_id": parent_session_id,
            "origin": "worker",
        }
        # 仅在群成员分派时附加 Bot 绑定，未指定时调用参数与既有行为完全一致
        if bot_id:
            create_kwargs["bot_id"] = bot_id
            create_kwargs["bot_version_id"] = bot_version_id
        session = await self._session_service.create_session(**create_kwargs)
        title = f"[Worker] {instruction[:24]}"
        async with self._uow_factory() as uow:
            await uow.session.update_title(session.id, title)
        return session

    async def _run_worker_chat(
            self,
            session_id: str,
            instruction: str,
            progress: Optional[Callable[[str], Any]],
            language: str | None = None,
    ) -> tuple[str, bool]:
        """消费Worker会话chat流至终态,返回(最终消息, 是否成功)

        事件持久化由chat管道既有逻辑完成;此处只跟踪最终答案与ErrorEvent。
        等待期间按墙钟节流发布进度心跳(防父会话300s无事件看门狗误杀)。

        Args:
            session_id: Worker会话 ID
            instruction: 委派指令
            progress: 进度发布回调
            language: 工作语言;``None``(开关关闭)保持中文原文
        """
        final_message = ""
        last_progress_at = 0.0

        async def _publish_progress(force: bool = False) -> None:
            nonlocal last_progress_at
            if progress is None:
                return
            now = time.monotonic()
            if not force and now - last_progress_at < _PROGRESS_INTERVAL_SECONDS:
                return
            last_progress_at = now
            try:
                result = progress(pick_localized(
                    f"Worker执行中: {instruction[:40]}",
                    f"Worker running: {instruction[:40]}",
                    language,
                ))
                if asyncio.iscoroutine(result):
                    await result
            except Exception as e:
                logger.debug(f"Worker progress heartbeat failed (degraded, ignored): {e}")

        await _publish_progress(force=True)
        async for event in self._agent_service.chat(
            session_id=session_id, message=instruction,
        ):
            if isinstance(event, MessageEvent) and getattr(event, "is_final", False):
                final_message = event.message or ""
            elif isinstance(event, ErrorEvent):
                await _publish_progress()
                return pick_localized(
                    f"Worker执行错误: {event.error}",
                    f"Worker execution error: {event.error}",
                    language,
                ), False
            await _publish_progress()
        return final_message or pick_localized(
            "(Worker未产出最终消息)",
            "(Worker produced no final message)",
            language,
        ), bool(final_message)

    async def _stop_worker_session(self, session_id: str) -> None:
        """停止Worker会话(超时/取消路径;失败仅告警)"""
        try:
            await self._agent_service.stop_session(session_id)
        except Exception as e:
            logger.warning(f"Worker session[{session_id}] stop failed (degraded, ignored): {e}")

    async def _collect_worker_files(self, session_id: str) -> List[Dict[str, Any]]:
        """收集Worker会话交付物清单(文件id/名/OSS key,回流与清单展示共用)"""
        try:
            async with self._uow_factory() as uow:
                session = await uow.session.get_by_id(session_id)
            if not session:
                return []
            return [
                {
                    "id": f.id,
                    "filename": f.filename,
                    "key": getattr(f, "key", "") or "",
                }
                for f in (session.files or [])
                if getattr(f, "filename", "")
            ]
        except Exception as e:
            logger.debug(f"Worker session[{session_id}] artifact collection failed (degraded to empty list): {e}")
            return []

    async def _ingest_files_to_parent(
            self,
            files: List[Dict[str, Any]],
            parent_sandbox,
    ) -> List[Dict[str, Any]]:
        """文件级回流: Worker交付物OSS下载后复制进主会话沙箱工作目录

        走FileStorage既有download_file(file_id)协议(DB记录→OSS对象);
        逐文件独立容错(失败项保留OSS清单标注,摘要兜底可下载);全链路降级
        不阻断委派返回。成功项追加parent_path字段(汇报中标注可直接访问)。
        """
        from app.domain.ports.sandbox.contract import SANDBOX_WORKDIR
        from app.domain.files.delivery.delivery_coordinator import sanitize_filename

        if not files or self._file_storage is None:
            return files
        for item in files:
            filename = item.get("filename") or ""
            file_id = item.get("id") or ""
            if not filename or not file_id:
                continue
            try:
                file_data, _ = await self._file_storage.download_file(file_id)
                target = f"{SANDBOX_WORKDIR}/{sanitize_filename(filename)}"
                result = await parent_sandbox.upload_file(
                    file_data=file_data, filepath=target, filename=filename,
                )
                if result.success:
                    item["parent_path"] = target
            except Exception as e:
                logger.warning(
                    f"Worker artifact return failed (falling back to OSS manifest): {filename}, error: {e}"
                )
        return files