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

"""E3会话唤醒服务: 后台任务完成回流唤醒 + 外部事件直通注入(共用基座)

两条消费链路:
1. E3异步工具回流唤醒: 沙箱回调端点(任意副本) → on_async_task_completed
   → GETDEL原子认领句柄绑定 → 会话WAITING校验 → 聚合同会话已完成句柄
   → 注入唤醒消息续接(复用chat管道: 会话锁/事件持久化/未读数全兼容)
2. Q4-B3事件直通: webhook触发任务配置直通会话 → inject_session_message
   → 向既有会话注入事件消息(而非新建会话)

设计要点:
- 跨副本安全: 句柄绑定与认领全部走Redis(GETDEL原子),回调落在任意副本
  均可正确路由;会话续接经chat管道在接收副本执行,事件落库+任务流SSE
  可被其他副本重连消费(与定时任务后台执行同机制)
- 幂等: 认领即消费,重复回调/多副本并发仅一次注入
- 忙重试: 会话RUNNING(用户正在交互)时按间隔重试,超限放弃并记指标
  (结果仍在回调流TTL窗口内,LLM后续task_wait可快路径取回)
"""
import asyncio
import logging
from typing import Any, Coroutine, Dict, List, Optional, Tuple

from app.application.agents.service import AgentService
from app.domain.sessions.models.event import ErrorEvent, WaitEvent
from app.domain.sessions.models.session import SessionStatus
from app.domain.ports.task.callback import TaskCallbackManager
from app.domain.agents.tools.async_handle import build_async_wake_message
from app.domain.ports.task.async_handle_registry import IAsyncHandleRegistry

logger = logging.getLogger(__name__)

# 唤醒聚合窗口(秒): 触发唤醒后短暂等待,合并同会话恰好同时完成的其他句柄,
# 减少多任务并发完成时的唤醒轮次(每轮唤醒=一次LLM续接,有真实成本)
_SIBLING_COLLECT_WINDOW_SECONDS = 2.0

# 会话忙碌重试策略: 注入时会话RUNNING(用户交互中)则退避重试,超限放弃
_BUSY_RETRY_ATTEMPTS = 6
_BUSY_RETRY_INTERVAL_SECONDS = 30.0

# 后台唤醒任务引用表: 防止fire-and-forget任务被GC(asyncio惯例),
# 完成后自动移出
_BACKGROUND_TASKS: set = set()


def spawn_wake_task(coro: Coroutine[Any, Any, Any]) -> None:
    """以fire-and-forget方式启动唤醒协程(持引用防GC,异常自消化)

    Args:
        coro: 协程对象
    """
    task = asyncio.create_task(coro)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)


class SessionWakeService:
    """会话唤醒服务(E3回流唤醒 + B3事件直通共用)"""

    def __init__(
            self,
            agent_service: AgentService,
            uow_factory,
            registry: IAsyncHandleRegistry,
            callback_manager: TaskCallbackManager,
    ) -> None:
        self._agent_service = agent_service
        self._uow_factory = uow_factory
        self._registry = registry
        self._callback_manager = callback_manager

    # ==================== E3: 后台任务完成回流唤醒 ====================

    async def on_async_task_completed(self, task_id: str, payload: Dict[str, Any]) -> None:
        """后台任务完成回流处理(沙箱回调端点调用,全容错不抛出)

        Args:
            task_id: 完成的异步任务ID
            payload: 完成载荷(success/message/data)
        """
        from app.core.metrics import observe_async_tool

        try:
            # 1.原子认领绑定(幂等锚点: 重复回调/多副本并发仅一次唤醒)
            binding = await self._registry.claim(task_id)
            if not binding:
                observe_async_tool("claim_miss")
                logger.debug(f"async task[{task_id}] callback has no session binding or already claimed, skipping wake")
                return
            session_id = binding.get("session_id") or ""
            if not session_id:
                observe_async_tool("wake_dropped")
                return

            # 2.聚合窗口: 合并同会话恰好同时完成的其他挂起句柄
            completed = [{"task_id": task_id, **self._slim_payload(payload)}]
            completed.extend(await self._collect_sibling_completions(session_id))

            # 3.状态校验: 仅WAITING(挂起等待)会话唤醒,其余状态放弃
            # (RUNNING=上一轮仍在跑属异常时序,COMPLETED=会话已正常收尾,均不注入)
            status = await self._get_session_status(session_id)
            if status is None or status != SessionStatus.WAITING:
                observe_async_tool("wake_dropped")
                logger.info(
                    f"session[{session_id}] state is {status}, giving up async task[{task_id}] wake injection"
                )
                return

            # 4.注入唤醒消息续接(忙重试内建)
            message = build_async_wake_message(completed)
            injected = await self.inject_session_message(session_id, message)
            if injected:
                logger.info(
                    f"session[{session_id}] woken and resumed by async task: "
                    f"handles={[c.get('task_id') for c in completed]}"
                )
        except Exception as e:
            # 唤醒链路异常不向回调端点传播(沙箱侧重试无益,结果留存回调流)
            observe_async_tool("wake_dropped")
            logger.exception(f"async task[{task_id}] return wake handling error: {e}")

    async def _collect_sibling_completions(self, session_id: str) -> List[Dict[str, Any]]:
        """聚合窗口内收集同会话其他已完成句柄(认领即消费,幂等)"""
        try:
            pending = await self._registry.session_pending(session_id)
            if not pending:
                # 触发句柄已在认领时移出,无其他挂起句柄则零等待快速通过
                return []
            await asyncio.sleep(_SIBLING_COLLECT_WINDOW_SECONDS)
            completed = []
            for tid in pending:
                payload = await self._callback_manager.peek(tid)
                if payload is None:
                    continue
                claimed = await self._registry.claim(tid)
                if claimed:
                    completed.append({"task_id": tid, **self._slim_payload(payload)})
            return completed
        except Exception as e:
            logger.warning(f"session[{session_id}] wake aggregation collection error (degraded to single-handle wake): {e}")
            return []

    @staticmethod
    def _slim_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
        """提取唤醒消息所需字段(截断防膨胀,data大块不进消息,LLM可按需复查产物)"""
        message = str(payload.get("message") or "")
        return {
            "success": bool(payload.get("success", True)),
            "message": message,
        }

    # ==================== 通用: 会话消息注入(B3直通共用) ====================

    async def inject_session_message(
            self,
            session_id: str,
            message: str,
            allowed_statuses: Optional[Tuple[SessionStatus, ...]] = None,
    ) -> bool:
        """向既有会话注入消息并驱动续接(复用chat管道,忙重试)

        Args:
            session_id: 目标会话
            message: 注入消息(以用户消息入会话历史)
            allowed_statuses: 允许注入的会话状态(缺省仅WAITING挂起唤醒;
                B3直通场景放宽为WAITING/COMPLETED/PENDING开新一轮)
        Returns:
            是否成功注入(忙碌重试耗尽返回False)
        """
        from app.core.metrics import observe_async_tool

        allowed = allowed_statuses or (SessionStatus.WAITING,)
        status = await self._get_session_status(session_id)
        if status is None:
            logger.warning(f"session[{session_id}] not found, giving up injection")
            return False
        if status not in allowed:
            logger.info(f"session[{session_id}] state is {status}(not in allowed set), giving up injection")
            return False

        for attempt in range(1, _BUSY_RETRY_ATTEMPTS + 1):
            busy = False
            suspended_again = False
            try:
                async for event in self._agent_service.chat(
                        session_id=session_id, message=message,
                ):
                    # 会话忙碌(用户交互中): 退避重试
                    if isinstance(event, ErrorEvent) and event.error_code == "SESSION_BUSY":
                        busy = True
                    # 续接轮再次挂起(新的task_wait挂起): 本轮注入使命已完成
                    if isinstance(event, WaitEvent) and event.async_handles:
                        suspended_again = True
            except Exception as e:
                logger.warning(
                    f"session[{session_id}] inject message error (attempt {attempt}): {e}", exc_info=True,
                )
                await asyncio.sleep(_BUSY_RETRY_INTERVAL_SECONDS)
                continue

            if suspended_again:
                observe_async_tool("wake_injected")
                return True
            if not busy:
                observe_async_tool("wake_injected")
                return True
            observe_async_tool("wake_busy")
            logger.info(
                f"session[{session_id}] busy, injection retry {attempt}/{_BUSY_RETRY_ATTEMPTS}"
            )
            await asyncio.sleep(_BUSY_RETRY_INTERVAL_SECONDS)

        observe_async_tool("wake_dropped")
        logger.warning(
            f"session[{session_id}] injection retries exhausted (result kept in callback stream, can be manually recovered)"
        )
        return False

    async def _get_session_status(self, session_id: str) -> Optional[SessionStatus]:
        """查询会话状态(容错: 异常返回None由调用方放弃注入)"""
        try:
            async with self._uow_factory() as uow:
                session = await uow.session.get_by_id(session_id)
            return session.status if session else None
        except Exception as e:
            logger.warning(f"query session[{session_id}] state query error: {e}")
            return None