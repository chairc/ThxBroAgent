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

"""聊天事件流 mixin：任务输出流消费、断连补发与跨副本任务可见性宽限。"""
import asyncio
import logging
import re
import time
from app.domain.agents.delivery.failure_guidance import apply_guidance
from app.domain.agents.language import pick_localized, resolve_session_working_language, status_text
from app.domain.ports.task.task import Task
from app.domain.sessions.models.event import BaseEvent, DoneEvent, ErrorEvent, Event, MessageEvent, WaitEvent
from app.domain.sessions.models.session import Session
from pydantic import TypeAdapter
from typing import AsyncGenerator, Optional
from app.application.agents.runtime.shared import (
    OUTPUT_STREAM_BLOCK_MS,
    TASK_NO_EVENT_TIMEOUT,
    _FALLBACK_REPLAY_COUNT,
    _MAX_REPLAY_COUNT,
    _TASK_POLL_INTERVAL,
    _TASK_SOFT_WARNING_TIMEOUT,
    _TASK_VISIBILITY_GRACE,
)

logger = logging.getLogger(__name__)

# Redis Stream ID 格式: "timestamp-sequence"(纯数字-纯数字)
_STREAM_START_ID_PATTERN = re.compile(r"^\d+-\d+$")


class ChatEventStreamMixin:
    """聊天事件流 mixin：任务输出流消费、断连补发与跨副本任务可见性宽限。"""

    async def replay_missed_events(
            self, session_id: str, last_event_id: str,
    ) -> AsyncGenerator[BaseEvent, None]:
        """补发断连期间产生的事件，用于SSE重连后的断点续传

        流式读取优化: 改用repository.get_events_after仅查询events列并按需切片,
        避免原get_by_id加载完整Session(含memories/files大字段)造成的内存与反序列化开销。
        单轮SSE重连: Session领域对象反序列化 → 仅events JSONB列+limit条事件反序列化。

        最多补发_MAX_REPLAY_COUNT条，避免大量事件阻塞SSE。
        last_event_id未找到时回退补发最近_FALLBACK_REPLAY_COUNT条。

        Args:
            session_id: 会话 ID
            last_event_id: 最后事件 ID
        """
        try:
            async with self._uow_factory() as uow:
                result = await uow.session.get_events_after(
                    session_id, last_event_id,
                    limit=_MAX_REPLAY_COUNT,
                    fallback_limit=_FALLBACK_REPLAY_COUNT,
                )
            if result is None:
                return  # 会话不存在

            missed, found = result
            if not found and last_event_id:
                # last_event_id未命中(可能已过期或来自旧会话): 记录回退日志便于排查
                logger.warning(
                    f"session[{session_id}] last_event_id[{last_event_id}] not found in history events, "
                    f"falling back to replay last {_FALLBACK_REPLAY_COUNT} events"
                )

            for event in missed:
                yield event

            if missed:
                logger.info(f"session[{session_id}] replayed {len(missed)} disconnected events")
        except Exception as e:
            logger.warning(f"session[{session_id}] failed to replay disconnected events: {e}")

    # 重构: chat()方法拆分,提取输出流消费为独立方法
    # 原chat()约170行,输出流消费循环占30行且逻辑独立,提取后chat()聚焦于
    # 会话状态管理与异常兜底,可读性/可测性提升

    async def _consume_output_stream(
            self,
            session_id: str,
            task: Task,
            latest_event_id: Optional[str],
            user_id: Optional[str] = None,
    ) -> AsyncGenerator[BaseEvent, None]:
        """从任务输出流消费事件并转发(重构提取)

        循环条件: task存在且(任务未完成 或 输出流还有未读事件)
        修复竞态条件: task.done可能在最终事件(DoneEvent/is_final消息)入队后才变为True,
        此时输出流中可能还有事件未读取,必须继续drain

        无事件超时保护
        连续TASK_NO_EVENT_TIMEOUT秒无事件产出则认为任务卡死,
        发送ErrorEvent通知前端并取消卡死任务。

        检测到结束事件(DoneEvent/ErrorEvent/WaitEvent)时:
        - 注册沙箱延迟销毁(TTL后自动清理,续接时取消)
        - 退出循环

        Args:
            session_id: 会话ID
            task: 任务实例
            latest_event_id: 上次消费的事件ID(用于断连恢复; 非法格式/空值回退流头回放)

        Yields:
            BaseEvent: 从输出流读取的事件
        """
        # 续传游标仅接受合法 Redis Stream ID("数字-数字"): DB事件id(UUID)或空值
        # 直接透传会让队列层回退 '$' 并跳过输出流中已入队事件(如最终答案/标题),
        # 此类情况从流头 '0-0' 全量回放, 前端按 event_id 去重。
        if not latest_event_id or not _STREAM_START_ID_PATTERN.match(latest_event_id):
            latest_event_id = "0-0"
        last_event_time = time.time()
        # 软警告计时器(60秒无事件时发送"任务执行中"提示)
        # 连接保活由EventSourceResponse(ping=15)的SSE comment帧自动处理,无需额外心跳。
        last_warning_time = time.time()
        # 软警告文案按会话工作语言渲染,首次触发时解析一次并复用(单轮语言不变)
        warning_text: Optional[str] = None

        while task and (not task.done or not await task.output_stream.is_empty()):
            # 从输出消息队列中获取数据
            event_id, event_str = await task.output_stream.get(
                start_id=latest_event_id, block_ms=OUTPUT_STREAM_BLOCK_MS
            )
            # 防御: get()返回(None,None)时(超时无数据)不覆盖latest_event_id,
            # 否则下次start_id=None→'$'会跳过未消费事件导致前端漏显
            if event_id is not None:
                latest_event_id = event_id
            if event_str is None:
                if task.done:
                    # 任务已结束,检查输出流是否还有未读事件
                    # (如_execute_task在异常时写入的ErrorEvent,可能因竞态在get超时后才入队)
                    if await task.output_stream.is_empty():
                        break
                    # 还有未读事件,继续drain
                    continue

                # 无事件硬超时检测(300秒)
                # 连续TASK_NO_EVENT_TIMEOUT秒无事件,认为任务卡死(沙箱不可达/LLM无响应等)
                idle_seconds = time.time() - last_event_time
                if idle_seconds >= TASK_NO_EVENT_TIMEOUT:
                    logger.error(
                        f"session[{session_id}] task[{task.id}] no-event timeout"
                        f" ({TASK_NO_EVENT_TIMEOUT}s), cancelling stuck task"
                    )
                    # P1修复(生产a419e1c9): 取消前先持久化准确超时事件并写停止标记。
                    # 原实现超时ErrorEvent仅推SSE不落库,刷新后历史只可见runner取消
                    # 处理器误判产出的"任务执行被异常中断,请重试"(看门狗cancel不写
                    # 停止标记,被_is_genuine_cancellation判为内部取消泄漏)。
                    # 落库让历史可见准确原因;停止标记让runner按"真实取消"分类,
                    # 以DoneEvent静默收尾,不再写误导性错误事件(标记由新一轮chat
                    # 开始时_remove_stop_request清除,或TTL=300s自然过期,跨副本
                    # 经Redis可见)。两步均为尽力执行,内部自容错,失败不阻断强杀。
                    timeout_language = await resolve_session_working_language(
                        self._uow_factory, session_id,
                    )
                    timeout_error = pick_localized(
                        f"任务执行超时({TASK_NO_EVENT_TIMEOUT}秒无响应),请重试",
                        f"Task execution timed out (no response for {TASK_NO_EVENT_TIMEOUT}s); please retry",
                        timeout_language,
                    )
                    await self._persist_round_error(
                        session_id, timeout_error,
                        error_code="TASK_TIMEOUT", retryable=True,
                        user_message=pick_localized(
                            f"任务执行超时（{TASK_NO_EVENT_TIMEOUT}秒无响应）。"
                            f"可能是网络或服务波动，点击\"重试本轮\"可重新执行。",
                            f"Task execution timed out (no response for {TASK_NO_EVENT_TIMEOUT}s). "
                            f"This may be a network or service fluctuation; click \"Retry this round\" "
                            f"to run it again.",
                            timeout_language,
                        ),
                        language=timeout_language,
                    )
                    await self._add_stop_request(session_id)
                    # 先取消卡死的任务(释放资源),再yield事件
                    # (async generator在yield后可能不继续执行,关键操作必须在yield前)
                    task.cancel()
                    # 更新会话状态为COMPLETED
                    try:
                        asyncio.create_task(self._safe_complete_session(session_id))
                    except RuntimeError:
                        logger.warning(f"session[{session_id}] unable to create background task completion session")
                    await self._schedule_sandbox_ttl(session_id)
                    yield apply_guidance(ErrorEvent(
                        error=timeout_error, error_code="TASK_TIMEOUT", retryable=True,
                        user_message=pick_localized(
                            f"任务执行超时（{TASK_NO_EVENT_TIMEOUT}秒无响应），可重试本轮。",
                            f"Task execution timed out (no response for {TASK_NO_EVENT_TIMEOUT}s); "
                            f"you can retry this round.",
                            timeout_language,
                        ),
                    ), language=timeout_language)
                    break

                # 60秒软警告(任务执行中,请稍候)
                # 连接保活由EventSourceResponse(ping=15)的SSE comment帧自动处理,
                # 此处仅提供用户进度反馈。每60秒yield一个is_streaming软警告MessageEvent,
                # 前端isHeartbeatMessage识别后自动过滤,不污染对话历史。
                now = time.time()
                if now - last_warning_time >= _TASK_SOFT_WARNING_TIMEOUT:
                    if warning_text is None:
                        warning_text = status_text(
                            "task_running",
                            await resolve_session_working_language(self._uow_factory, session_id),
                        )
                    yield MessageEvent(
                        role="assistant",
                        message=warning_text,
                        is_streaming=True,
                        is_heartbeat=True,
                    )
                    last_warning_time = now

                logger.debug(f"in session[{session_id}] no event content found in output queue")
                continue

            # 收到事件,重置超时计时器
            last_event_time = time.time()

            # 反序列化事件并设置ID
            event = TypeAdapter(Event).validate_json(event_str)
            event.id = event_id
            logger.debug(f"from session[{session_id}] got event: {type(event).__name__}")

            yield event

            # 检测结束事件: 注册沙箱TTL后退出循环
            if isinstance(event, (DoneEvent, ErrorEvent, WaitEvent)):
                # DoneEvent/ErrorEvent安全兜底: 任务正常或异常终止时,
                # AgentTaskRunner.invoke()应在退出前更新会话状态为COMPLETED,
                # 但可能因DB写入失败/竞态/anyio cancel scope等原因未成功更新,
                # 导致会话永久卡在running状态(会话90f747bf根因: 第二轮HTML生成
                # 完成后DoneEvent已产出但状态仍为running)。
                # 修复: DoneEvent也触发_safe_complete_session作为兜底,确保状态更新。
                # WaitEvent不触发(会话应保持WAITING状态等待用户回复)。
                if isinstance(event, (DoneEvent, ErrorEvent)):
                    try:
                        asyncio.create_task(self._safe_complete_session(session_id))
                    except RuntimeError:
                        logger.warning(f"session[{session_id}] unable to create background task completion session")
                    # S2桌面终局通知: 用户有在线节点时推送(节流去重, 自身全降级)
                    if user_id:
                        try:
                            asyncio.create_task(self._notify_desktop_session_end(
                                session_id, user_id, is_error=isinstance(event, ErrorEvent),
                            ))
                        except RuntimeError:
                            pass
                    # C4效果回流: 会话终局批量回填技能使用记录的session_done(全降级)
                    try:
                        asyncio.create_task(self._mark_skill_usage_outcome(
                            session_id, done=isinstance(event, DoneEvent),
                        ))
                    except RuntimeError:
                        pass
                await self._schedule_sandbox_ttl(session_id)
                break

    async def _wait_task_visible(self, session_id: str, session: Session) -> Optional[Task]:
        """跨副本任务可见性宽限重查(task_id已落库但get()返回None时调用)

        覆盖三类场景:
        1. invoke()内执行协程先于Redis状态键写入的短暂窗口
        2. Redis瞬时抖动导致get()降级返回None
        3. 执行副本崩溃(状态键未写入,任务确已死亡)
        直接判死会误杀1/2场景的存活任务,故按_TASK_POLL_INTERVAL周期重查,
        宽限期内可见则返回任务实例,否则返回None交由调用方按既有语义收敛。

        Returns: 任务实例(可见) / None(宽限耗尽仍不可见)
        """
        deadline = time.time() + _TASK_VISIBILITY_GRACE
        while time.time() < deadline:
            await asyncio.sleep(_TASK_POLL_INTERVAL)
            task = await self._get_task(session)
            if task is not None:
                logger.info(f"session[{session_id}] task became visible within grace period, resuming output stream")
                return task
        logger.warning(
            f"session[{session_id}] task[{session.task_id}]{_TASK_VISIBILITY_GRACE}s still not visible"
            f" (executing replica may have crashed), converging as task lost"
        )
        return None
