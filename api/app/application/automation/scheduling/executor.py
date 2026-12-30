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

"""自动化任务执行器: 无状态执行管线, 被调度器(自动)与路由(手动触发)共用

执行流程(§2.4):
1. 加载任务 + 归属快照(任务不存在→直接返回)
2. 原子认领执行权(同一任务仅一个running) + 写入worker_id/租约
3. 建会话 + 设置标题
4. 消费事件流，区分明确完成、转入等待和异常中断
5. 更新执行记录状态/完成时间/清除租约 + 更新任务last_run_at/last_triggered_at
6. 递增会话未读数(用户在会话列表看到提醒, US-5)

多副本一致性:
- 手动触发与定时触发共用 claim_running(DB advisory lock), 避免并发双跑
- 执行期间心跳续期 lease_expires_at; 崩溃后由 reconcile_orphaned_executions
  仅回收租约过期记录, 不会误伤其他副本的活跃任务

两种调用模式:
- 自动触发(execute_scheduled): 调度器调用, 全流程同步执行
- 手动触发(trigger): 路由调用, 准备阶段同步(创建会话), 执行阶段后台异步,
  立即返回execution(含session_id), 前端据此跳转会话页实时观看

关键约束(§2.6):
- started_at/finished_at为naive datetime(落库红线)
- chat的finally块会清零未读数, 执行完成后需重新递增(US-5未读提醒)
- 执行超时由asyncio.wait_for兜底(默认7200s)
"""
import asyncio
import logging
import os
import socket
import time
import uuid
from contextlib import suppress
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable, Optional, List

from app.core.i18n import localized
from app.application.agents.service import AgentService
from app.application.sessions.lifecycle.service import SessionService
from app.domain.app_config.models.app_config import AutomationConfig
from app.domain.automation.models.automation import (
    ScheduledTask,
    TemplateTask,
    TaskExecution,
    TaskExecutionEnv,
    TaskType,
    TriggerType,
    ExecutionStatus,
)
from app.domain.sessions.models.event import DoneEvent, ErrorEvent, MessageEvent, WaitEvent
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.ports.runtime.providers import get_online_node

logger = logging.getLogger(__name__)

# 执行租约(秒): 心跳续期间隔须显著小于租约, 崩溃后由对账按租约过期回收
_EXECUTION_LEASE_SECONDS = 600
_LEASE_HEARTBEAT_SECONDS = 60


def _build_worker_id() -> str:
    """构建当前进程实例标识(主机+pid+随机后缀, 重启后不复用)"""
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"


class _ExecutionLeaseLostError(RuntimeError):
    """执行租约丢失(记录可能已被其他worker接管), 必须立即中止当前执行"""


class TaskExecutor:
    """自动化任务执行器(进程级单例, 长期持有SessionService, AgentService惰性解析)

    多副本安全: 通过数据库原子认领(claim_running)保证同一任务仅一个执行者,
    并通过执行租约+心跳区分"崩溃孤儿"与"其他副本活跃任务"。
    """

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            session_service: SessionService,
            agent_service: Optional[AgentService],
            config: AutomationConfig,
            routine_service_provider: Optional[Callable[[], Any]] = None,
            agent_service_provider: Optional[Callable[[], Awaitable[AgentService]]] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._session_service = session_service
        self._agent_service = agent_service
        self._agent_service_provider = agent_service_provider
        self._config = config
        # 组合根注入的惰性提供者(应用层不依赖 bootstrap,避免反向依赖)
        self._routine_service_provider = routine_service_provider
        self._worker_id = _build_worker_id()
        # 执行租约心跳与丢失信号(execution_id -> task/event)
        self._lease_heartbeats: dict[str, asyncio.Task] = {}
        self._lease_lost_events: dict[str, asyncio.Event] = {}

    def set_agent_service(self, agent_service: AgentService) -> None:
        """刷新持有的AgentService引用

        应用配置变更(LLM配置热更新)触发AgentService单例重建后,
        由依赖注入层调用此方法同步引用,避免自动化任务继续使用过期LLM配置。

        Args:
            agent_service: 智能体服务
        """
        self._agent_service = agent_service

    async def _resolve_agent_service(self) -> AgentService:
        """解析AgentService(惰性解析并缓存)

        执行器在无可用模型时也可正常构建(任务列表/调度不受阻),
        仅实际执行对话前才解析AgentService;此时无模型将抛出对应业务错误。

        Returns:
            AgentService: 智能体服务
        """
        if self._agent_service is not None:
            return self._agent_service
        if self._agent_service_provider is None:
            raise RuntimeError("AgentService is not configured for TaskExecutor")
        self._agent_service = await self._agent_service_provider()
        return self._agent_service

    async def execute_scheduled(self, task: ScheduledTask) -> None:
        """执行调度器已认领的任务快照，避免再次读取到另一份排程"""
        try:
            execution = await self._prepare_execution(
                TaskType.SCHEDULED, task.id, TriggerType.SCHEDULE, None, None, scheduled_task=task,
            )
            if execution.status == ExecutionStatus.RUNNING and execution.session_id:
                await self._run_execution(execution)
        except Exception as e:
            logger.error(f"scheduled task[{task.id}] automatic execution error: {e}", exc_info=True)

    async def reconcile_orphaned_executions(self) -> None:
        """回收租约已过期的孤儿执行记录(多副本安全)

        仅按 lease_expires_at 过期条件更新, 不会误伤其他副本仍在心跳的活跃任务;
        原子条件更新可被多个副本并发执行而不产生竞态。
        """
        now = datetime.now()
        # 无租约字段的存量记录回收兜底: 以执行超时作为宽限期
        stale_before = now - timedelta(seconds=self._config.execution_timeout_seconds)
        try:
            async with self._uow_factory() as uow:
                count = await uow.task_execution.fail_expired_running(
                    now=now,
                    stale_before=stale_before,
                    error=localized("The execution lease expired, so the run was marked as orphaned"),
                )
            if count:
                logger.info(f"orphan execution record reclamation completed: {count} expired running records marked as failed")
        except Exception as e:
            logger.error(f"orphan execution record reclamation failed (does not affect main flow): {e}", exc_info=True)

    async def trigger(
            self,
            task_type: TaskType,
            task_id: str,
            trigger_type: TriggerType,
            message_override: Optional[str] = None,
            attachments_override: Optional[List[str]] = None,
    ) -> TaskExecution:
        """手动触发执行: 准备阶段同步(建会话), 执行阶段后台异步

        立即返回execution(含session_id), 前端据此跳转会话页实时观看。

        Args:
            task_type: 任务类型
            task_id: 任务 ID
            trigger_type: 触发类型
            message_override: 消息覆盖值
            attachments_override: 附件覆盖值
        """
        execution = await self._prepare_execution(
            task_type, task_id, trigger_type, message_override, attachments_override,
        )
        if execution.status == ExecutionStatus.SKIPPED:
            return execution
        if execution.session_id is None:
            return execution  # 会话创建失败, 已标记failed

        # 后台执行chat事件流(不阻塞响应)
        asyncio.create_task(self._run_execution(execution))
        return execution

    async def _prepare_execution(
            self,
            task_type: TaskType,
            task_id: str,
            trigger_type: TriggerType,
            message_override: Optional[str],
            attachments_override: Optional[List[str]],
            scheduled_task: Optional[ScheduledTask] = None,
    ) -> TaskExecution:
        """准备阶段: 加载任务→原子认领执行权→建会话

        返回的execution已包含session_id(除非任务不存在/重叠跳过/会话创建失败)。
        """
        # 1.加载任务 + 归属快照
        task_name, user_id, message, attachments, execution_env = (
            await self._load_task_snapshot(task_type, task_id, message_override, attachments_override, scheduled_task)
        )
        if user_id is None:
            logger.info(f"task[{task_id}] not found, skipping execution (task may have been deleted)")
            return self._build_skipped_execution(
                task_type, task_id, "", "", trigger_type, "任务不存在",
            )

        # 2.本机任务前置校验(S4): execution_env=local_node要求用户桌面节点在线,
        #     离线时直接落库失败记录(不建会话不跑Agent), 节点上线后的下一次调度自然重试
        if (
            task_type == TaskType.SCHEDULED
            and execution_env == TaskExecutionEnv.LOCAL_NODE
            and not await self._is_local_node_online(user_id)
        ):
            logger.warning(f"task[{task_id}] target environment is user local but node offline, marked failed")
            now = datetime.now()
            execution = TaskExecution(
                task_id=task_id,
                task_type=task_type,
                task_name=task_name,
                user_id=user_id,
                trigger_type=trigger_type,
                status=ExecutionStatus.FAILED,
                message_snapshot=message,
                attachments_snapshot=attachments,
                error=localized(
            "The local node is offline, so this local task did not run "
            "(it retries on the next schedule after the node comes back online)",
        ),
                started_at=now,
                finished_at=now,
            )
            async with self._uow_factory() as uow:
                await uow.task_execution.save(execution)
            return execution

        # 3.原子认领执行权并创建running记录
        #    手动触发与定时触发共用同一认领入口, 以DB advisory lock串行化,
        #    并顺带回收该任务租约已过期的旧running记录。
        now = datetime.now()
        # 无租约字段的存量记录回收兜底: 以执行超时作为宽限期,避免滚动发布误伤旧副本
        null_lease_stale_before = now - timedelta(seconds=self._config.execution_timeout_seconds)
        execution = TaskExecution(
            task_id=task_id,
            task_type=task_type,
            task_name=task_name,
            user_id=user_id,
            trigger_type=trigger_type,
            status=ExecutionStatus.RUNNING,
            message_snapshot=message,
            attachments_snapshot=attachments,
            worker_id=self._worker_id,
            lease_expires_at=now + timedelta(seconds=_EXECUTION_LEASE_SECONDS),
            started_at=now,
        )
        async with self._uow_factory() as uow:
            claimed = await uow.task_execution.claim_running(
                execution=execution,
                now=now,
                stale_before=null_lease_stale_before,
            )
        if not claimed:
            logger.info(f"task[{task_id}] previous execution not finished, skipped this time (overlap protection)")
            # 不落库跳过记录(避免执行历史噪音), 仅返回内存对象供调用方判断
            return self._build_skipped_execution(
                task_type, task_id, task_name, user_id, trigger_type,
                "上一次执行未结束,本次跳过(重叠保护)",
            )

        # 4.认领成功后立即启动租约心跳(S6): 覆盖会话创建/标题更新/执行全程,
        #    避免准备阶段耗时超过租约期限导致其他副本接管
        self._start_lease_heartbeat(execution)

        # 5.创建会话并设置标题(会话标题为任务名, automation_task_id关联自动化任务便于列表合并展示,
        #    automation_task_type区分定时/模板任务, 前端据此展示不同图标与标签)
        try:
            session = await self._session_service.create_session(
                user_id=user_id,
                automation_task_id=task_id,
                automation_task_type=task_type.value,
                origin="automation",
            )
            await self._session_service.update_title(session.id, task_name)
            execution.session_id = session.id
            async with self._uow_factory() as uow:
                # 仅更新session_id,避免整行写回覆盖心跳刚续期的租约
                await uow.task_execution.set_session_id(execution.id, session.id)
        except Exception as e:
            logger.error(f"task[{task_id}] session creation failed: {e}", exc_info=True)
            await self._finalize_execution(execution, ExecutionStatus.FAILED, f"创建会话失败: {e}")
        except BaseException:
            # 取消等BaseException: 必须回收心跳,避免后台任务泄漏
            await self._stop_lease_heartbeat(execution.id)
            raise
        return execution

    async def _run_execution(self, execution: TaskExecution) -> None:
        """执行阶段: 消费chat事件流(带超时) + 更新终态 + 递增未读数"""
        if execution.session_id is None:
            return
        session_id = execution.session_id
        message = execution.message_snapshot
        attachments = list(execution.attachments_snapshot)

        # 消费chat事件流(带超时兜底), 执行期间由心跳持续续期租约;
        # 租约丢失时立即取消Agent流并停止会话,防止旧worker与新worker重复执行
        timeout = self._config.execution_timeout_seconds
        lease_lost = self._lease_lost_events.get(execution.id) or asyncio.Event()
        finalized = False
        try:
            try:
                outcome = await asyncio.wait_for(
                    self._consume_with_lease(
                        session_id, message, attachments, lease_lost,
                    ),
                    timeout=timeout,
                )
                finalized = await self._finalize_execution(execution, outcome, None)
                if finalized:
                    logger.info("task[%s] execution %s, session[%s]", execution.task_id, outcome.value, session_id)
            except asyncio.TimeoutError:
                logger.error(f"task[{execution.task_id}] execution timed out ({timeout}s), session[{session_id}]")
                finalized = await self._finalize_execution(
                    execution, ExecutionStatus.FAILED, f"执行超时({timeout}秒)",
                )
                await self._safe_stop_session(session_id)
            except _ExecutionLeaseLostError:
                logger.error(
                    f"task[{execution.task_id}] execution lease lost, aborting and stopping session[{session_id}]"
                )
                await self._finalize_execution(
                    execution, ExecutionStatus.FAILED, "执行租约丢失, 已中止执行",
                )
                await self._safe_stop_session(session_id)
                return
            except asyncio.CancelledError:
                # 进程关闭/任务被取消: 终态落库防止孤儿running记录, 然后传播取消
                logger.warning(f"task[{execution.task_id}] execution cancelled (process shutdown?), session[{session_id}]")
                await self._finalize_execution(
                    execution, ExecutionStatus.FAILED, "执行被取消(进程关闭)",
                )
                raise
            except Exception as e:
                logger.error(f"task[{execution.task_id}] execution error: {e}", exc_info=True)
                finalized = await self._finalize_execution(
                    execution, ExecutionStatus.FAILED, f"{type(e).__name__}: {e}",
                )
                await self._safe_stop_session(session_id)
        finally:
            await self._stop_lease_heartbeat(execution.id)

        # 租约丢失/记录已被接管: 不再更新任务触发时间与未读数,避免与新执行重复计数
        if not finalized:
            logger.warning(
                f"task[{execution.task_id}] execution record not written back (lease lost or taken over by another worker), skipping subsequent stats"
            )
            return

        # 更新任务最近触发时间
        await self._update_task_trigger_time(execution.task_type, execution.task_id)

        # 递增未读数(US-5: 执行完成后用户在会话列表看到提醒)
        if execution.status in (ExecutionStatus.SUCCESS, ExecutionStatus.WAITING):
            try:
                await self._session_service.increment_unread(session_id)
            except Exception as e:
                logger.warning(f"session[{session_id}] failed to increment unread count (non-blocking): {e}")

    async def _consume_with_lease(
            self,
            session_id: str,
            message: str,
            attachments: List[str],
            lease_lost: asyncio.Event,
    ) -> ExecutionStatus:
        """消费chat事件流,同时监听租约丢失信号; 丢失时取消流并抛出中止异常"""
        chat_task = asyncio.create_task(
            self._consume_chat_stream(session_id, message, attachments)
        )
        lost_task = asyncio.create_task(lease_lost.wait())
        try:
            done, _ = await asyncio.wait(
                {chat_task, lost_task}, return_when=asyncio.FIRST_COMPLETED,
            )
            if lost_task in done and lease_lost.is_set():
                chat_task.cancel()
                with suppress(asyncio.CancelledError):
                    await chat_task
                raise _ExecutionLeaseLostError("执行租约已丢失")
            lost_task.cancel()
            with suppress(asyncio.CancelledError):
                await lost_task
            return await chat_task
        finally:
            for task in (chat_task, lost_task):
                if not task.done():
                    task.cancel()
            for task in (chat_task, lost_task):
                with suppress(asyncio.CancelledError, Exception):
                    await task

    def _start_lease_heartbeat(self, execution: TaskExecution) -> None:
        """启动执行租约心跳(幂等)"""
        if execution.id in self._lease_heartbeats:
            return
        lease_lost = asyncio.Event()
        self._lease_lost_events[execution.id] = lease_lost
        self._lease_heartbeats[execution.id] = asyncio.create_task(
            self._heartbeat_loop(execution, lease_lost)
        )

    async def _stop_lease_heartbeat(self, execution_id: str) -> None:
        """停止并回收执行租约心跳"""
        self._lease_lost_events.pop(execution_id, None)
        task = self._lease_heartbeats.pop(execution_id, None)
        if task is not None and not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    async def _heartbeat_loop(
            self, execution: TaskExecution, lease_lost: asyncio.Event,
    ) -> None:
        """周期性续期执行租约; 续期失败或持续异常超过租约期限时发出丢失信号"""
        last_success = time.monotonic()
        while True:
            await asyncio.sleep(_LEASE_HEARTBEAT_SECONDS)
            try:
                next_expiry = datetime.now() + timedelta(seconds=_EXECUTION_LEASE_SECONDS)
                async with self._uow_factory() as uow:
                    renewed = await uow.task_execution.renew_lease(
                        execution_id=execution.id,
                        worker_id=self._worker_id,
                        lease_expires_at=next_expiry,
                    )
                if not renewed:
                    logger.error(
                        f"task[{execution.task_id}] lease renewal failed (record terminated or taken over), aborting execution"
                    )
                    lease_lost.set()
                    return
                last_success = time.monotonic()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                elapsed = time.monotonic() - last_success
                if elapsed >= _EXECUTION_LEASE_SECONDS:
                    logger.error(
                        f"task[{execution.task_id}] lease renewal failed continuously for {elapsed:.0f}s, aborting execution: {e}"
                    )
                    lease_lost.set()
                    return
                logger.warning(f"task[{execution.task_id}] lease renewal error (retry next round): {e}")

    async def _load_task_snapshot(
            self,
            task_type: TaskType,
            task_id: str,
            message_override: Optional[str],
            attachments_override: Optional[List[str]],
            scheduled_task: Optional[ScheduledTask] = None,
    ) -> tuple:
        """加载任务并构建执行快照(任务名/用户ID/message/attachments/执行环境)

        Returns:
            (task_name, user_id, message, attachments, execution_env)
            任务不存在时返回 ("", None, "", [], TaskExecutionEnv.AUTO)
        """
        routine_id: Optional[str] = None
        if task_type == TaskType.SCHEDULED:
            task = scheduled_task
            if task is None:
                async with self._uow_factory() as uow:
                    task = await uow.scheduled_task.get_by_id(task_id)
            if task is None:
                return "", None, "", [], TaskExecutionEnv.AUTO
            routine_id = task.routine_id
            snapshot = (task.name, task.user_id, task.message, list(task.attachments), task.execution_env)
        else:
            async with self._uow_factory() as uow:
                task_t: Optional[TemplateTask] = await uow.template_task.get_by_id(task_id)
            if task_t is None:
                return "", None, "", [], TaskExecutionEnv.AUTO
            message = message_override if message_override is not None else task_t.message
            attachments = list(attachments_override) if attachments_override is not None else list(task_t.attachments)
            snapshot = (task_t.name, task_t.user_id, message, attachments, TaskExecutionEnv.AUTO)
        # Q5例程绑定: 定时/手动触发以例程模板渲染(时间变量/默认值填槽,缺失槽
        # 附注由LLM处置);渲染降级时回落静态message原文(渲染在uow块外,避免嵌套连接)
        if routine_id and task_type == TaskType.SCHEDULED and message_override is None:
            rendered = await self._render_routine_message(routine_id)
            if rendered:
                name, uid, _msg, atts, env = snapshot
                snapshot = (name, uid, rendered, atts, env)
        return snapshot

    async def _is_local_node_online(self, user_id: str) -> bool:
        """用户桌面节点是否在线(S4本机任务前置校验)

        bridge查询内部Redis异常时返回None→False(fail-safe: 按离线处理,
        任务标记失败可重试, 优于误放行后在云端空跑)。
        """
        try:
            return await get_online_node(user_id) is not None
        except Exception as e:
            logger.warning(f"query user[{user_id}] local node online status check failed (treated as offline): {e}")
            return False

    async def _render_routine_message(self, routine_id: str) -> Optional[str]:
        """Q5: 渲染例程模板(无上下文,仅内置时间变量+槽位默认值)

        经独立RoutineService实现(归属渲染降级语义);解析失败返回None由
        调用方回落静态message。惰性构建避免未启用例程时的无谓开销。
        """
        try:
            routine_service = await self._routine_service_provider()
            return await routine_service.render_for_trigger(routine_id)
        except Exception as e:
            logger.warning(f"routine[{routine_id}] render service resolution failed (falling back to static instruction): {e}")
            return None

    def _build_skipped_execution(
            self,
            task_type: TaskType,
            task_id: str,
            task_name: str,
            user_id: str,
            trigger_type: TriggerType,
            reason: str,
    ) -> TaskExecution:
        """构建跳过型执行记录(任务不存在等场景, 仅内存对象不落库)"""
        now = datetime.now()
        return TaskExecution(
            task_id=task_id,
            task_type=task_type,
            task_name=task_name,
            user_id=user_id,
            trigger_type=trigger_type,
            status=ExecutionStatus.SKIPPED,
            error=reason,
            started_at=now,
            finished_at=now,
        )

    async def _consume_chat_stream(
            self, session_id: str, message: str, attachments: List[str],
    ) -> ExecutionStatus:
        """消费完整事件流，等待只结束本次自动轮次，续跑由原会话负责"""
        waiting = False
        completed = False
        agent_service = await self._resolve_agent_service()
        async for event in agent_service.chat(
            session_id=session_id,
            message=message,
            attachments=attachments if attachments else None,
        ):
            if isinstance(event, ErrorEvent):
                raise RuntimeError(f"Agent执行错误: {event.error}")
            if isinstance(event, WaitEvent):
                waiting = True
            elif isinstance(event, DoneEvent) or (
                isinstance(event, MessageEvent) and event.role == "assistant" and event.is_final
            ):
                completed = True
        if waiting:
            return ExecutionStatus.WAITING
        if completed:
            return ExecutionStatus.SUCCESS
        raise RuntimeError("Chat stream ended without a completion or wait event")

    async def _finalize_execution(
            self,
            execution: TaskExecution,
            status: ExecutionStatus,
            error: Optional[str],
    ) -> bool:
        """条件更新执行记录终态,返回是否成功写回

        仅当记录仍为running且worker_id归属本进程时才更新,避免失去租约的
        旧worker覆盖其他副本已接管的新执行记录。
        """
        finished_at = datetime.now()
        execution.status = status
        execution.error = error
        execution.finished_at = finished_at
        execution.lease_expires_at = None  # 终态记录不再持有执行租约
        finalized = False
        try:
            async with self._uow_factory() as uow:
                finalized = await uow.task_execution.finalize_running(
                    execution_id=execution.id,
                    worker_id=self._worker_id,
                    status=status.value,
                    error=error,
                    finished_at=finished_at,
                )
        except Exception as e:
            # UoW提交失败仅warning(§2.6-3), 不阻断主流程
            logger.warning(f"execution record[{execution.id}] terminal state persistence failed: {e}")
        finally:
            await self._stop_lease_heartbeat(execution.id)
        if not finalized:
            logger.warning(
                f"execution record[{execution.id}] terminal state not written back (lease lost or taken over by another worker)"
            )
        return finalized

    async def _update_task_trigger_time(self, task_type: TaskType, task_id: str) -> None:
        """更新任务最近触发时间(scheduled→last_run_at, template→last_triggered_at)"""
        now = datetime.now()
        try:
            async with self._uow_factory() as uow:
                if task_type == TaskType.SCHEDULED:
                    await uow.scheduled_task.update_last_run_at(task_id, now)
                else:
                    await uow.template_task.update_last_triggered_at(task_id, now)
        except Exception as e:
            logger.warning(f"task[{task_id}] failed to update trigger time (non-blocking): {e}")

    async def _safe_stop_session(self, session_id: str) -> None:
        """安全停止会话(超时/异常时清理资源, 失败不阻断)"""
        try:
            agent_service = await self._resolve_agent_service()
            await agent_service.stop_session(session_id)
        except Exception as e:
            logger.warning(f"session[{session_id}] stop failed (non-blocking): {e}")