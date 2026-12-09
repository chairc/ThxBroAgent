#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""聊天管线 mixin：一轮会话的锁获取、任务创建等待、输出流转发与收尾。"""
import asyncio
import logging
import time
from app.application.errors.exceptions import BadRequestError
from app.core.features import is_queued_execution_enabled
from app.core.timeutil import utc_now
from app.domain.agents.classification.query_intent_classifier import DIRECT_REPLY_QUERY_TYPES, classify_query_type
from app.domain.agents.delivery.failure_guidance import apply_guidance
from app.domain.agents.language import pick_localized, resolve_session_working_language, status_text
from app.domain.sessions.models.event import BaseEvent, DoneEvent, ErrorEvent, MessageEvent
from app.domain.sessions.models.session import Session, SessionStatus
from app.domain.sessions.models.session_queue import QueueDispatchConflict
from datetime import datetime
from typing import AsyncGenerator, Dict, List, Optional
from app.application.agents.runtime.shared import (
    _CREATE_TASK_TIMEOUT,
    _seconds_since,
)

logger = logging.getLogger(__name__)


class ChatPipelineMixin:
    """聊天管线 mixin：一轮会话的锁获取、任务创建等待、输出流转发与收尾。"""

    async def chat(
            self,
            session_id: str,
            message: Optional[str] = None,
            attachments: Optional[List[str]] = None,
            latest_event_id: Optional[str] = None,
            timestamp: Optional[datetime] = None,
            local_approval_mode: Optional[str] = None,
            local_workspace_dirs: Optional[List[str]] = None,
            client_origin: Optional[str] = None,
            skill_ids: Optional[List[str]] = None,
            model_id: Optional[str] = None,
            enqueue_on_busy: bool = False,
            internal_queue_item_id: Optional[str] = None,
    ) -> AsyncGenerator[BaseEvent, None]:
        """根据传递的信息调用Agent服务发起对话请求

        local_approval_mode/local_workspace_dirs为会话级本地节点作用域(W2):
        每次任务可选(WorkBuddy语义), 内存态随轮次覆盖不落库——缺省(不传)
        表示回退节点面板默认行为(清除上一轮残留)。
        client_origin(AP): 会话客户端来源(desktop/web, chat路由层按UA标记识别),
        驱动本机文件交付方式路由——桌面=本地打开/预览(不经OSS), web=上传会话附件;
        缺省按web处理(定时任务等无HTTP上下文入口)。
        enqueue_on_busy(P1-3): 仅用户路由显式开启; 忙碌时入队而非返回 SESSION_BUSY。
            内部调用方(唤醒/自动化/Worker/分叉/A2A)保持默认 False, 语义逐项不变。
        internal_queue_item_id(P1-3): 队列派发回放本轮时传入; 表示会话锁已由派发侧
            持有, 此处不再抢锁, 且不得再次入队(冲突时抛 QueueDispatchConflict 回队)。

        Args:
            session_id: 会话 ID
            message: 消息内容
            attachments: 附件列表
            latest_event_id: 最新事件 ID
            timestamp: 时间戳
            local_approval_mode: 本地审批模式
            local_workspace_dirs: 本地工作区目录
            client_origin: 客户端来源
            skill_ids: 技能 ID 列表
            model_id: 消息级模型选择（官方/个人模型 ID，None=部署主模型）
            enqueue_on_busy: 忙碌时是否入队
            internal_queue_item_id: 内部队列条目 ID
        """
        # 首响应分段埋点T0: 以chat入口为基准, 后续建任务/沙箱/工具/Flow/计划
        # 各阶段统一上报startup_trace(纯日志, 无行为变化; 用于定位"准备环境"耗时)
        trace_t0 = time.monotonic()
        logger.info(f"startup_trace session={session_id} phase=submit elapsed_ms=0")
        internal_turn = internal_queue_item_id is not None
        queueing_enabled = (
                bool(message)
                and not internal_turn
                and enqueue_on_busy
                and self._queued_execution is not None
                and is_queued_execution_enabled()
        )
        # 会话级本地作用域登记(W2): 仅新消息轮次更新(重连恢复不携带不清理)。
        # 排队路径推迟到"确认本轮执行"时登记, 避免排队消息提前覆盖正在运行的轮次。
        scope_applied = False
        if message and not queueing_enabled and not internal_turn:
            await self._apply_round_scope(
                session_id, local_approval_mode, local_workspace_dirs, client_origin, skill_ids,
                model_id=model_id,
            )
            scope_applied = True
        # 会话锁(Redis分布式优先, asyncio.Lock兜底)
        # 关键修复: 仅在投递新消息时获取锁,SSE重连恢复(空消息)跳过锁获取
        # 原因: 任务运行中锁被持有,SSE重连恢复需要读取输出流,不应被锁拒绝
        # 安全性: 空消息请求只读取输出流(幂等),不投递消息,无并发风险
        lock_acquired = False
        if message and not internal_turn:
            if not await self._try_lock_session(session_id):
                if queueing_enabled:
                    queued_event = await self._enqueue_queued_message(
                        session_id, message, attachments, local_approval_mode,
                        local_workspace_dirs, client_origin, skill_ids,
                        model_id=model_id,
                    )
                    if queued_event is not None:
                        yield queued_event
                        return
                logger.warning(f"session[{session_id}] processing in progress, rejecting concurrent request")
                from app.core.metrics import session_lock_rejected
                session_lock_rejected()
                # 业务性繁忙错误: retryable=False(等待即可, 无需重试按钮)
                busy_language = await resolve_session_working_language(
                    self._uow_factory, session_id, message,
                )
                yield ErrorEvent(
                    error=pick_localized(
                        "该会话正在处理中，请等待当前任务完成后再试",
                        "This session is still processing; please wait for the current "
                        "task to finish and try again",
                        busy_language,
                    ),
                    error_code="SESSION_BUSY", retryable=False,
                )
                return
            lock_acquired = True
            # 严格 FIFO: 会话虽空闲但仍有排队项时, 新消息必须排在队尾而非插队执行
            if queueing_enabled and await self._session_has_pending(session_id):
                queued_event = await self._enqueue_queued_message(
                    session_id, message, attachments, local_approval_mode,
                    local_workspace_dirs, client_origin, skill_ids,
                    model_id=model_id,
                )
                if queued_event is not None:
                    yield queued_event
                    return

        try:
            # 预初始化task，防止异常发生在task赋值前时except块引用未定义变量
            task = None
            # 批量化: 跟踪本轮是否产出事件,仅在有事件时才在finally调度未读清零后台Task,
            # 保留原始语义(无事件→不UPDATE),避免空轮次产生无意义DB写入
            events_produced = False
            try:
                # 1.检查会话是否存在
                async with self._uow_factory() as uow:
                    session = await uow.session.get_by_id(session_id)
                if not session:
                    logger.error(f"attempted to chat with nonexistent task session[{session_id}]")
                    raise RuntimeError("任务会话不存在, 请核实后重试")

                # U4 群聊直呼: 解析 @ 目标并登记本轮 Bot 覆盖
                # 不存在/无权/停用/多义 → 显式用户可见错误(不静默忽略、不降级协调者)
                if message:
                    try:
                        await self._resolve_group_turn_override(session, message)
                    except BadRequestError as exc:
                        err_text = str(exc)
                        yield apply_guidance(ErrorEvent(
                            error=err_text,
                            error_code="BOT_MENTION_INVALID",
                            retryable=False,
                            user_message=err_text,
                        ))
                        return

                # 2.获取对应会话任务
                task = await self._get_task(session)

                # 3.判断是否传递了message
                if message:
                    # 4.判断是否需要投递消息：
                    #    会话RUNNING且任务存活(task.done=False)时，任务仍在运行并产出输出，
                    #    仅需恢复输出流读取，跳过消息投递，避免SSE重连导致重复LLM处理。
                    #    （AgentTaskRunner.invoke()在WaitEvent后返回，session→WAITING，
                    #     task.done→True，所以WAITING状态一定走重建分支，不会误跳过）
                    is_task_alive = task is not None and not task.done
                    if session.status == SessionStatus.RUNNING and is_task_alive:
                        if internal_turn:
                            # 派发回放撞上另一轮真实运行(锁失效场景): 回队而非丢弃
                            raise QueueDispatchConflict(session_id)
                        if queueing_enabled:
                            queued_event = await self._enqueue_queued_message(
                                session_id, message, attachments, local_approval_mode,
                                local_workspace_dirs, client_origin, skill_ids,
                            )
                            if queued_event is not None:
                                yield queued_event
                                return
                        logger.info(f"session[{session_id}] task still running, resuming output stream read (skipping message delivery)")
                    else:
                        # 5.需要创建新任务或重建死任务：
                        #    a) 会话非RUNNING状态（已完成或空闲）
                        #    b) 任务不存在
                        #    c) 任务已死(done=True)——死任务复用会导致输出流永不产数据，会话卡死
                        # 6.优先更新latest_message并通知前端(在任务创建之前)
                        #    原因: 任务创建(_create_task)涉及沙箱准备,耗时较长(秒级)。
                        #    若在任务创建后才更新latest_message,会话列表会长时间不显示
                        #    新会话(空会话被get_all_by_user过滤),用户感知为"延迟显示"。
                        #    提前到任务创建之前,确保会话收到消息后立即出现在列表中。
                        # 排队/派发路径: 本轮确认执行时才登记作用域(off 态此前已登记)
                        if not scope_applied:
                            await self._apply_round_scope(
                                session_id, local_approval_mode,
                                local_workspace_dirs, client_origin, skill_ids,
                                model_id=model_id,
                            )
                            scope_applied = True
                        # 统一 naive UTC 基准(见 core.timeutil): 进程时区非UTC时
                        # 用本地 datetime.now() 会让列表排序与时间显示整体错位
                        msg_timestamp = timestamp or utc_now()
                        async with self._uow_factory() as uow:
                            await uow.session.update_latest_message(
                                session_id=session_id,
                                message=message,
                                timestamp=msg_timestamp,
                            )
                        # 同步更新内存中的session对象:
                        # _create_task内部调用save(session)会通过update_from_domain更新标量字段,
                        # 若不同步内存对象,save会用旧值(None)覆盖刚写入的latest_message,
                        # 导致会话列表过滤掉该会话(空latest_message被get_all_by_user过滤)。
                        # (events/files/memories已由update_from_domain排除,无需此处同步)
                        session.latest_message = message
                        session.latest_message_at = msg_timestamp
                        # 通知前端SSE会话列表刷新(latest_message变更,空会话→有消息)
                        # 不await: 通知失败不阻断消息投递,5s兜底轮询会补偿
                        asyncio.create_task(self._notify_session_update(session.user_id))

                        is_dead_task = task is not None and task.done
                        if session.status != SessionStatus.RUNNING or task is None or is_dead_task:
                            if is_dead_task:
                                logger.warning(f"session[{session_id}] detected dead task (task.done=True), rebuilding task to restore output stream")
                            if task is not None:
                                task.cancel()

                            # bugfix:从文件数据库中查询数据并更新attachments实际内容
                            # attachments None保护，防止Optional[List[str]]=None时崩溃
                            async with self._uow_factory() as uow:
                                db_attachments = [await uow.file.get_by_id(fid) for fid in (attachments or [])]

                            # 7.创建一个人类消息事件
                            message_event = MessageEvent(
                                role="user",
                                message=message,
                                attachments=[attachment for attachment in db_attachments if attachment is not None],
                            )

                            # 核心重构: 消息前置持久化 + 后台任务创建 + SSE轮询等待
                            #
                            # 问题: _create_task涉及沙箱创建(20s+),在SSE流中直接await会:
                            #   1. 阻塞事件输出 → 用户20s内看不到自己的消息
                            #   2. SSE断连 → shield保护任务但重连请求过早标记COMPLETED
                            #   3. yield StepEvent+return → 前端无限循环"正在准备任务环境"
                            #
                            # 修复:
                            #   a. 先持久化message_event → 用户消息立即可见(事件API+SSE)
                            #   b. 后台asyncio.create_task执行_create_task → 不阻塞SSE流
                            #   c. SSE流yield message_event → 用户立即在聊天界面看到消息
                            #   d. _wait_for_task轮询等待task就绪 → SSE保持连接,不循环
                            #   e. task就绪后进入_consume_output_stream → 正常输出任务事件

                            # a. 持久化用户消息(在_create_task之前,确保立即可见)
                            async with self._uow_factory() as uow:
                                await uow.session.add_event(session_id, message_event)
                            # 防御性同步: add_event是DB原子操作,不更新内存session对象。
                            # 同步内存events保持一致性,避免下游代码读取到过期值
                            # (update_from_domain已修复为不覆盖events,此处为双重保险)
                            session.events = session.events + [message_event]

                            # 新一轮开始: 清除上一轮残留的停止标记
                            # 停止语义属于"上一轮运行";Redis标记TTL=300s内的残留
                            # 会把用户显式发起的新消息误判为停止请求,导致
                            # "暂停后发送继续"无响应(会话70327605根因:
                            # _create_task完成后命中残留标记而不启动任务)。
                            # 此处清除后,用户在_create_task期间点击停止仍会被
                            # _create_and_invoke_task_background的停止检查正常捕获。
                            await self._remove_stop_request(session_id)

                            # 记录本轮前的旧task_id: 续接会话在_create_task完成前,
                            # DB仍残留上一轮task_id,等待循环必须以"新值出现"为就绪
                            # 判据,否则首次轮询即命中旧值提前脱钩(生产cb362859根因)
                            stale_task_id = session.task_id

                            # 等待文案分流: 关键词快路径(纯本地,无LLM调用)识别闲聊/简单问答,
                            # 避免简单问题也显示"正在准备运行环境"; 未命中/不确定时保持默认文案,
                            # 后续由直答运行器推送"正在思考"心跳覆盖(见DirectReplyRunner)。
                            # WAITING/RUNNING需续接原任务,不会走直答,保持默认文案。
                            # 文案按本轮工作语言渲染(续接消息回溯会话历史判定)。
                            fast_query_type = None
                            if session.status in (SessionStatus.PENDING, SessionStatus.COMPLETED):
                                fast_query_type = classify_query_type(
                                    message,
                                    has_attachments=any(att is not None for att in db_attachments),
                                )
                            warning_key = (
                                "direct_reply_waiting"
                                if fast_query_type in DIRECT_REPLY_QUERY_TYPES
                                else "prepare_env"
                            )
                            warning_language = await resolve_session_working_language(
                                self._uow_factory, session_id, message,
                            )
                            creating_warning_text = status_text(warning_key, warning_language)

                            # b. 后台创建任务(shield保护,独立于SSE连接生命周期)
                            asyncio.create_task(
                                self._create_and_invoke_task_background(
                                    session_id, session, message_event, trace_t0,
                                )
                            )

                            # c. 立即yield到SSE流(用户看到自己的消息)
                            # SSE断连时此处CancelledError,但后台任务已在执行不受影响
                            yield message_event
                            events_produced = True

                            # d. 轮询等待后台_create_task完成,期间60秒软警告
                            # _wait_for_task期间SSE流无事件产出,连接保活由ping comment帧处理。
                            # 每60秒yield is_streaming软警告MessageEvent,前端显示"正在准备运行环境"。
                            # 就绪判据: task_id出现区别于本轮前的新值(见stale_task_id注释);
                            # 失败感知: "任务创建中"标记曾被观测到后消失 → 后台已终结
                            # (成功路径先写新task_id再清标记,不会误判;COMPLETED状态不可
                            # 作失败信号——续接会话创建期间本就处于上一轮的COMPLETED终态)。
                            wait_result: Dict[str, Optional[Session]] = {}
                            async for heartbeat in self._wait_for_created_task(
                                    session_id, stale_task_id, message_event,
                                    creating_warning_text, wait_result,
                            ):
                                yield heartbeat
                            latest_session = wait_result.get("session")
                            if latest_session is None:
                                # 后台任务失败/超时/用户停止 → 补发等待期间已持久化
                                # 的事件(后台失败路径已落ErrorEvent,经DB补发确保用户
                                # 可感知失败原因)后,发送DoneEvent关闭流
                                logger.warning(f"session[{session_id}] waiting for background task timed out or failed, closing SSE stream")
                                if message_event.id:
                                    async for event in self.replay_missed_events(
                                            session_id, message_event.id,
                                    ):
                                        yield event
                                        events_produced = True
                                yield DoneEvent()
                                return

                            # e. 获取task并更新session引用
                            session = latest_session
                            task = await self._get_task(session)
                            if task is None:
                                logger.warning(
                                    f"session[{session_id}] task_id saved but _get_task returned None"
                                    f" (task may have just ended or Redis state not ready)"
                                )
                                yield DoneEvent()
                                return

                            # 新task使用独立的output stream,旧latest_event_id在新stream中无意义。
                            # 根因: yield message_event的SSE event id为UUID格式(非Redis stream ID),
                            # 透传到output_stream.get(start_id=UUID)会触发Redis "Invalid stream ID"错误。
                            # 从'0-0'开始读取而非'$': 后台任务在consumer挂载前就可能已写入事件
                            # (如DirectReplyRunner的TitleEvent/心跳),'$'只读新消息会导致这些
                            # 早到事件被永久丢弃(前端表现为"当前会话标题需刷新才显示")。
                            # 注意必须用'0-0':队列层校验仅接受"数字-数字"格式,裸'0'会兜底回'$'。
                            # 新stream专属于本轮任务,全量读取不会产生跨轮重复。
                            latest_event_id = "0-0"

                # 10.记录日志展示会话已启动
                logger.info(f"session[{session_id}] started")
                logger.info(f"session[{session_id}] task instance: {task}")

                # 防御性修复: task为None(任务已过期/被Redis清理/API重启后内存丢失)时,
                # 会话已无法继续产出事件。若直接关闭SSE流而不更新状态,
                # 前端将因SSE_STREAM_END+会话仍非COMPLETED而500ms无限重连(高频空转循环)。
                # 根因场景:
                #   1. 恢复卡住的WAITING/RUNNING会话时,旧task_id对应的Redis Stream已过期
                #   2. API重启后内存task实例丢失但DB状态未更新
                #   3. 多worker模式下task在其他worker中创建,当前worker的_task_registry中找不到
                # 修复: 无论会话当前状态如何,只要task为None就更新为COMPLETED + 发送DoneEvent,
                # 通知前端正常结束,防止无限重连空转。
                #
                # DoneEvent去重(会话90f747bf根因): 前端SSE断连后会自动重连,
                # 每次重连命中此分支都会创建并持久化一个DoneEvent,导致单个会话
                # 累积数百个重复DoneEvent(实测239个)。修复: 仅在会话状态非COMPLETED时
                # 持久化DoneEvent(首次完成),后续重连仅向SSE客户端yield DoneEvent
                # 以正常关闭流,不重复写库。
                if task is None:
                    was_already_completed = session.status == SessionStatus.COMPLETED

                    # WAITING状态: AgentTaskRunner产出WaitEvent(ask_user等待用户回复)后
                    # invoke()返回,task.done=True,session→WAITING。空流重连到达时
                    # task=None(注册表已清除),仅yield DoneEvent关闭SSE流,保持WAITING状态。
                    # 不能标记COMPLETED: 否则前端将waiting→completed,用户无法续接会话,
                    # 且空流重连每次收到DoneEvent→SSE_STREAM_END→重连,形成350+次循环。
                    if session.status == SessionStatus.WAITING:
                        logger.info(
                            f"session[{session_id}] WAITING state (task ended),"
                            f" sending DoneEvent to close SSE stream, keeping WAITING for user reply"
                        )
                        yield DoneEvent()
                        events_produced = True
                        return

                    # SSE重连期间_create_task可能仍在后台执行
                    # 不再yield StepEvent+return(会导致前端循环"正在准备任务环境"),
                    # 改为内联轮询session.task_id等待task就绪,SSE连接保持打开。
                    # 覆盖PENDING与RUNNING(RUNNING为重连误标COMPLETED后被后台恢复的中间态),
                    # 等待判定: 优先Redis"任务创建中"标记(跨副本权威信号);
                    # 标记缺失时按本轮消息时间计时兜底(created_at在重发消息场景会
                    # 高估创建时长导致误标COMPLETED,生产会话624b4eb8根因)。
                    if (
                        not was_already_completed
                        and session.status in (SessionStatus.PENDING, SessionStatus.RUNNING)
                        and not session.task_id
                    ):
                        is_creating = await self._is_task_creating(session_id)
                        creation_started_at = session.latest_message_at or session.created_at
                        creation_age = _seconds_since(creation_started_at)
                        if is_creating or creation_age < _CREATE_TASK_TIMEOUT:
                            remaining = max(0, int(_CREATE_TASK_TIMEOUT - creation_age))
                            logger.info(
                                f"session[{session_id}] SSE reconnect: task is None but "
                                f"[{session.status.value}]+task_id is empty"
                                f" (creation marker={'present' if is_creating else 'missing'},"
                                f" message sent this round {creation_age:.0f}s),"
                                f" waiting for background _create_task to complete (up to {remaining}s)"
                            )
                            # SSE重连也发送60秒软警告,避免重连期间界面空白
                            reconnect_result: Dict[str, Optional[Session]] = {}
                            async for heartbeat in self._wait_for_reconnect_task(
                                    session_id, remaining, reconnect_result,
                            ):
                                yield heartbeat
                            latest_session = reconnect_result.get("session")
                            if latest_session is not None:
                                # task已就绪,继续输出流
                                session = latest_session
                                task = await self._get_task(session)
                                if task is not None:
                                    logger.info(f"session[{session_id}] SSE reconnect: task became ready, resuming output stream")
                                    # 跳过下方的COMPLETED标记,进入_consume_output_stream
                                    pass
                            if task is None:
                                # 等待超时或后台失败
                                logger.warning(
                                    f"session[{session_id}] SSE reconnect: wait for _create_task timed out or failed, marking as COMPLETED"
                                )
                        else:
                            logger.warning(
                                f"session[{session_id}] task is None, elapsed since this round message sent {creation_age:.0f}s"
                                f" (threshold {_CREATE_TASK_TIMEOUT}s) with no creation marker,"
                                f" treating _create_task as failed, marking as COMPLETED"
                            )

                    # 跨副本可见性宽限: task_id已落库但get()返回None时短周期重查,
                    # 避免误杀启动窗口内/Redis抖动下的存活任务(生产cb362859根因)
                    if (
                        task is None
                        and not was_already_completed
                        and session.status in (SessionStatus.PENDING, SessionStatus.RUNNING)
                        and session.task_id
                    ):
                        task = await self._wait_task_visible(session_id, session)
                        if task is None:
                            # 宽限期间本轮可能已被他方完结,重读状态避免重复持久化DoneEvent
                            async with self._uow_factory() as uow:
                                latest = await uow.session.get_by_id(session_id)
                            if latest is not None:
                                session = latest
                                was_already_completed = (
                                    session.status == SessionStatus.COMPLETED
                                )

                    # task仍为None: 任务确实不存在(过期/丢失/创建失败),标记为COMPLETED
                    if task is None:
                        logger.warning(
                            f"session[{session_id}] task is None (task lost/expired),"
                            f" current state[{session.status}]"
                            f"{'(already completed, only closing SSE stream without re-persisting DoneEvent)' if was_already_completed else 'updating to COMPLETED to prevent infinite frontend reconnect'}"
                        )
                        if not was_already_completed:
                            async with self._uow_factory() as uow:
                                await uow.session.update_status(
                                    session_id, SessionStatus.COMPLETED
                                )
                                done_event = DoneEvent()
                                await uow.session.add_event(session_id, done_event)
                        else:
                            # 会话已完成: 仅向SSE客户端发送DoneEvent关闭流,不重复持久化
                            done_event = DoneEvent()
                        yield done_event
                        events_produced = True
                        return

                # 11.从任务的输出流中读取数据(重构: 提取到 _consume_output_stream)
                # 循环条件/竞态修复/结束事件检测/沙箱TTL注册 均封装在 _consume_output_stream 内
                # 批量化: 未读计数清零统一由finally块的后台Task执行,不在循环内UPDATE
                async for event in self._consume_output_stream(
                        session_id, task, latest_event_id, user_id=session.user_id,
                ):
                    yield self._decorate_bot_identity(session_id, event)
                    events_produced = True  # 标记本轮已产出事件,finally据此决定是否UPDATE

                # 兜底: 任务结束但未产出任何事件(如_execute_task异常但ErrorEvent写入也失败)
                # 此时task.done=True且输出流为空,_consume_output_stream直接退出
                if not events_produced and task is not None and task.done:
                    logger.warning(
                        f"session[{session_id}] task ended without producing any events, task may have terminated abnormally"
                    )
                    try:
                        asyncio.create_task(self._safe_complete_session(session_id))
                    except RuntimeError:
                        logger.warning(f"session[{session_id}] unable to create background task completion session")
                    fallback_language = await resolve_session_working_language(
                        self._uow_factory, session_id, message,
                    )
                    fallback_error = ErrorEvent(error=pick_localized(
                        "任务执行异常,未产出任何结果,请重试",
                        "The task failed without producing any result; please retry",
                        fallback_language,
                    ))
                    try:
                        async with self._uow_factory() as uow:
                            await uow.session.add_event(session_id, fallback_error)
                    except Exception as add_err:
                        logger.warning(f"session[{session_id}] failed to add fallback error event: {add_err}")
                    yield fallback_error
                    events_produced = True

                # 16.循环外面表示这次任务AI端的已结束
                logger.info(f"session[{session_id}] this round finished")
            except asyncio.CancelledError:
                # SSE断连时sse_starlette通过anyio cancel scope取消当前协程,
                # CancelledError继承BaseException,不会被except Exception捕获。
                # shield已保护_create_task+消息投递+task.invoke(),此处被取消说明:
                #   - shield外yield message_event被取消(任务已启动,后台继续运行),或
                #   - _consume_output_stream读取被取消(任务已运行,后台继续),或
                #   - shield之前的await被取消(task可能为None,会话保持原状态)
                # 不取消task: 任务应在后台独立运行完毕,SSE断连不影响任务执行。
                # finally块通过asyncio.create_task释放锁(独立Task不受cancel scope影响)。
                # 重新抛出CancelledError: 遵循anyio取消语义,让上层清理资源。
                logger.info(
                    f"session[{session_id}] chat cancelled (SSE disconnected),"
                    f" task={'started, continues in background' if task is not None else 'not created, session keeps original state'}"
                )
                raise
            except Exception as e:
                # 17.记录日志并返回错误事件
                logger.error(f"task session[{session_id}] error: {str(e)}")

                # 取消可能仍在运行的后台任务，防止资源泄漏
                if task is not None and not task.done:
                    try:
                        task.cancel()
                        logger.info(f"session[{session_id}] background task cancelled after exception")
                    except Exception as cancel_err:
                        logger.warning(f"session[{session_id}] failed to cancel background task: {cancel_err}")

                # 在独立Task中安全更新会话状态为COMPLETED，避免僵尸会话
                # （独立Task不受当前anyio cancel scope影响，数据库操作可正常完成）
                try:
                    asyncio.create_task(self._safe_complete_session(session_id))
                except RuntimeError:
                    logger.warning(f"session[{session_id}] unable to create background task completion session")

                event = ErrorEvent(error=str(e))
                try:
                    async with self._uow_factory() as uow:
                        await uow.session.add_event(session_id, event)
                except (asyncio.CancelledError, Exception) as add_err:
                    logger.warning(f"session[{session_id}] failed to add error event (client may have disconnected): {add_err}")
                yield event
                events_produced = True  # 错误事件也计入产出,finally据此决定是否UPDATE
            finally:
                # 18.会话完整传递给前端后，表示至少用户肯定收到了这些消息，所以不应该有未读消息数
                # 注意：当SSE客户端断开连接时，sse_starlette使用anyio cancel scope取消当前Task中
                # 所有的await操作（asyncio.shield也无法对抗anyio的cancel scope）。
                # 如果在finally块中直接执行数据库操作，该操作会被立即取消，并且SQLAlchemy在尝试
                # 终止被中断的连接时也会被取消，从而产生ERROR日志并可能污染连接池。
                # 解决方案：将数据库更新操作放到独立的asyncio Task中执行，新Task不受当前
                # cancel scope的影响，可以正常完成数据库操作。
                #
                # 批量化: 仅在本轮产出过事件时才调度未读清零后台Task,
                # 保留语义(无事件→不UPDATE),避免空轮次产生无意义DB写入
                if events_produced:
                    try:
                        asyncio.create_task(self._safe_update_unread_count(session_id))
                    except RuntimeError:
                        # 事件循环已关闭（如应用正在关闭），无法创建后台任务
                        logger.warning(f"session[{session_id}] unable to create background task to update unread count")
        finally:
            # 释放会话锁(仅在获取了锁时才释放)
            # 关键修复: 必须使用asyncio.create_task在独立Task中执行release
            # SSE断连时anyio cancel scope会取消当前协程所有await操作,
            # 直接await _unlock_session会被cancel,Redis锁未释放,
            # 导致会话持续返回"该会话正在处理中"直至TTL=300s过期。
            # 独立Task不受当前cancel scope影响,可正常完成DEL操作。
            # 兜底: create_task失败(事件循环关闭)时,Redis锁TTL=300s自动过期
            if lock_acquired:
                try:
                    if self._queued_execution is not None and is_queued_execution_enabled():
                        # 释放锁后再 kick, 保证排队消息在锁空闲时才可能开始
                        asyncio.create_task(self._unlock_session_and_kick(session_id))
                    else:
                        asyncio.create_task(self._unlock_session(session_id))
                except RuntimeError:
                    # 事件循环已关闭(如应用正在关闭),Redis锁将通过TTL=300s自动过期
                    logger.warning(f"session[{session_id}] unable to create lock release task (event loop may be closed), waiting for TTL expiry")
                except Exception as e:
                    logger.warning(f"session[{session_id}] schedule lock release task failed (non-blocking): {e}")
