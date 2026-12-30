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

"""会话协调 mixin：排队派发入口、会话级预算/共享上下文登记与轮次作用域。"""
import logging
from app.domain.agents.tools.budget_tracker import resolve_default_budgets
from app.domain.app_config.models.app_config import AgentConfig
from app.domain.sessions.models.event import BaseEvent, ErrorEvent, QueuedEvent
from app.domain.agents.language import pick_localized, resolve_session_working_language
from app.domain.sessions.models.session import Session, SessionStatus
from app.domain.sessions.models.session_queue import QueueLimitExceeded, QueuedMessage, QueuedMessagePayload, build_preview
from typing import AsyncGenerator, Dict, List, Optional
from app.application.agents.runtime.shared import (
    _MAX_SESSION_BUDGET_OVERRIDES,
)

logger = logging.getLogger(__name__)


class SessionCoordinationMixin:
    """会话协调 mixin：排队派发入口、会话级预算/共享上下文登记与轮次作用域。"""

    async def is_round_active(self, session: Optional[Session]) -> bool:
        """该会话是否存在仍在产出事件的活跃轮次(排队派发的前置校验)

        以"状态 + 任务存活"为判据, 不依赖会话锁是否有效:
        锁过期/被误删时, 只要任务仍在跑, 仍判定为活跃。

        Args:
            session: 会话对象
        """
        if session is None or session.status != SessionStatus.RUNNING:
            return False
        task = await self._get_task(session)
        return task is not None and not task.done

    async def acquire_dispatch_lock(self, session_id: str, timeout: float = 5.0) -> bool:
        """排队派发抢会话锁(限时等待), 与用户请求侧互斥

        Args:
            session_id: 会话 ID
            timeout: 超时时间
        """
        return await self._lock_session_blocking(session_id, timeout=timeout)

    async def release_dispatch_lock(self, session_id: str) -> None:
        """排队派发释放会话锁

        Args:
            session_id: 会话 ID
        """
        await self._unlock_session(session_id)

    async def _unlock_session_and_kick(self, session_id: str) -> None:
        """释放会话锁后触发一次派发(本轮结束推进队首)"""
        await self._unlock_session(session_id)
        if self._queued_execution is not None:
            self._queued_execution.kick(session_id)

    async def run_queued_turn(self, item: QueuedMessage) -> AsyncGenerator[BaseEvent, None]:
        """回放排队消息为一轮执行(派发侧已持有会话锁, 此处不再抢锁)

        Args:
            item: 条目对象
        """
        payload = item.payload
        async for event in self.chat(
                session_id=item.session_id,
                message=payload.message,
                attachments=payload.attachment_ids,
                local_approval_mode=payload.local_approval_mode,
                local_workspace_dirs=payload.local_workspace_dirs,
                skill_ids=payload.skill_ids,
                model_id=payload.model_id,
                client_origin=payload.client_origin,
                internal_queue_item_id=item.id,
        ):
            yield event

    def set_session_tool_budgets(self, session_id: str, budgets: Dict[str, int]) -> None:
        """登记派生会话(Worker)子预算(进程内,同副本生效)

        额度来自父会话剩余预算切分,防止多个Worker各自使用默认满额造成放大;
        非法/非正额度忽略。登记数超上限时淘汰最早项(异常路径未清理的兜底)。

        Args:
            session_id: 会话 ID
            budgets: 预算映射
        """
        if not session_id or not budgets:
            return
        cleaned: Dict[str, int] = {}
        for name, value in budgets.items():
            try:
                amount = int(value)
            except (TypeError, ValueError):
                continue
            if name and amount > 0:
                cleaned[name] = amount
        if not cleaned:
            return
        if len(self._session_tool_budgets) >= _MAX_SESSION_BUDGET_OVERRIDES:
            oldest = next(iter(self._session_tool_budgets), None)
            if oldest is not None:
                self._session_tool_budgets.pop(oldest, None)
        self._session_tool_budgets[session_id] = cleaned

    def clear_session_tool_budgets(self, session_id: str) -> None:
        """清理派生会话子预算登记(Worker终态/取消/超时统一调用)

        Args:
            session_id: 会话 ID
        """
        self._session_tool_budgets.pop(session_id, None)

    def set_session_shared_context(self, session_id: str, block: str) -> None:
        """登记本轮共享上下文投影（Worker 从父群会话投影而来）

        只进入系统提示词，不写入会话记忆；投影内容来自父群 `session_events`，
        因此共享事实只有一份来源，不存在双写/复制。

        Args:
            session_id: 会话 ID
            block: 内容块
        """
        if not session_id or not block:
            return
        if len(self._session_shared_context) >= _MAX_SESSION_BUDGET_OVERRIDES:
            oldest = next(iter(self._session_shared_context), None)
            if oldest is not None:
                self._session_shared_context.pop(oldest, None)
        self._session_shared_context[session_id] = block

    def clear_session_shared_context(self, session_id: str) -> None:
        """清理会话共享上下文

        Args:
            session_id: 会话 ID
        """
        self._session_shared_context.pop(session_id, None)

    def _agent_config_for_session(self, session_id: str) -> AgentConfig:
        """按会话返回Agent配置(存在子预算登记时以默认预算为底叠加覆盖)

        以默认预算为底可避免未覆盖工具退化为无预算(Flow以整表替换默认值)。
        """
        overrides = self._session_tool_budgets.get(session_id)
        if not overrides:
            return self._agent_config
        merged = resolve_default_budgets(self._agent_config.tool_budgets)
        merged.update(overrides)
        return self._agent_config.model_copy(update={"tool_budgets": merged})

    async def _apply_round_scope(
            self,
            session_id: str,
            local_approval_mode: Optional[str],
            local_workspace_dirs: Optional[List[str]],
            client_origin: Optional[str],
            skill_ids: Optional[List[str]],
            model_id: Optional[str] = None,
    ) -> None:
        """登记本轮会话级作用域(本地节点/客户端来源/显式技能/模型选择)

        排队路径推迟到本轮获准执行时调用, 避免排队消息提前覆盖运行中的轮次。
        """
        mode = local_approval_mode if local_approval_mode in ("auto", "confirm", "readonly") else ""
        dirs = [str(d).strip() for d in (local_workspace_dirs or []) if str(d).strip()][:10]
        prefs = {"mode": mode, "dirs": dirs} if (mode or dirs) else None
        await self.save_local_prefs(session_id, prefs)
        # AP来源登记: 仅新消息轮次更新(随轮次覆盖, 重连恢复不动既有值)
        self._session_client_origin[session_id] = (
            "desktop" if client_origin == "desktop" else "web"
        )
        # 本轮显式选择技能登记(/ 调用): 任务创建时做权限/状态校验后注入
        self._session_selected_skill_ids[session_id] = [
            str(s).strip() for s in (skill_ids or []) if str(s).strip()
        ][:5]
        # 消息级模型选择: 随轮次覆盖(重连恢复不调用本方法, 不会清空)
        turn_models = getattr(self, "_session_turn_model", None)
        if turn_models is not None:
            turn_models[session_id] = (str(model_id).strip() or None) if model_id else None

    async def _session_has_pending(self, session_id: str) -> bool:
        """该会话是否仍有未开始执行的排队消息(严格 FIFO 判据)"""
        if self._queued_execution is None:
            return False
        try:
            return await self._queued_execution.has_pending(session_id)
        except Exception as exc:
            logger.warning(f"session[{session_id}] queue status query failed (treated as not queued): {exc}")
            return False

    async def _enqueue_queued_message(
            self,
            session_id: str,
            message: str,
            attachments: Optional[List[str]],
            local_approval_mode: Optional[str],
            local_workspace_dirs: Optional[List[str]],
            client_origin: Optional[str],
            skill_ids: Optional[List[str]],
            model_id: Optional[str] = None,
    ) -> Optional[BaseEvent]:
        """把本轮消息写入排队队列并返回待下发事件

        返回 QueuedEvent(成功) / ErrorEvent(超限); None 表示排队不可用(回落现状)。
        排队期间不写会话历史, 用户消息在派发开始执行时才落库。
        """
        if self._queued_execution is None:
            return None
        async with self._uow_factory() as uow:
            session = await uow.session.get_by_id(session_id)
        if session is None or not session.user_id:
            logger.warning(f"session[{session_id}] unable to determine owner user, giving up queueing")
            return None
        payload = QueuedMessagePayload(
            message=message,
            attachment_ids=[str(a) for a in (attachments or []) if a],
            skill_ids=[str(s).strip() for s in (skill_ids or []) if str(s).strip()][:5],
            local_approval_mode=local_approval_mode,
            local_workspace_dirs=[
                str(d).strip() for d in (local_workspace_dirs or []) if str(d).strip()
            ][:10],
            client_origin="desktop" if client_origin == "desktop" else "web",
            model_id=(str(model_id).strip() or None) if model_id else None,
        )
        try:
            result = await self._queued_execution.enqueue(session_id, session.user_id, payload)
        except QueueLimitExceeded as exc:
            language = await resolve_session_working_language(
                self._uow_factory, session_id,
            )
            text = pick_localized(
                {
                    "session": "该会话排队已满，请等待或取消",
                    "user": "排队任务过多，请稍后",
                    "global": "系统排队已满，请稍后再试",
                }.get(exc.dimension, "排队已满，请稍后"),
                {
                    "session": "This session's queue is full; please wait or cancel",
                    "user": "Too many queued tasks; please retry later",
                    "global": "The system queue is full; please retry later",
                }.get(exc.dimension, "The queue is full; please retry later"),
                language,
            )
            logger.info(f"session[{session_id}] queue limit exceeded[{exc.dimension}]")
            return ErrorEvent(error=text, error_code="QUEUE_FULL", retryable=False, user_message=text)
        except Exception as exc:
            logger.error(f"session[{session_id}] enqueue failed (falling back to current state): {exc}", exc_info=True)
            return None
        self._queued_execution.kick(session_id)
        return QueuedEvent(
            queue_id=result.item.id,
            status="queued",
            position=result.position,
            pending=result.pending,
            preview=build_preview(message),
        )
