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

"""聊天等待 mixin：任务创建/SSE 重连期间的就绪轮询与软警告心跳。"""
import asyncio
import logging
import time
from typing import AsyncGenerator, Dict, Optional

from app.application.agents.runtime.shared import (
    _CREATE_TASK_TIMEOUT,
    _TASK_POLL_INTERVAL,
    _TASK_SOFT_WARNING_TIMEOUT,
    _make_heartbeat_warning,
)
from app.domain.agents.language import resolve_session_working_language, status_text
from app.domain.sessions.models.event import BaseEvent, MessageEvent
from app.domain.sessions.models.session import Session, SessionStatus

logger = logging.getLogger(__name__)


class ChatTaskWaitMixin:
    """聊天等待 mixin：任务创建/SSE 重连期间的就绪轮询与软警告心跳。"""

    async def _wait_for_created_task(
            self,
            session_id: str,
            stale_task_id: Optional[str],
            message_event: MessageEvent,
            warning_text: str,
            result: Dict[str, Optional[Session]],
    ) -> AsyncGenerator[BaseEvent, None]:
        """轮询等待后台 _create_task 写入新 task_id

        就绪判据为 task_id 出现区别于本轮前的新值; 失败感知依赖本轮错误事件
        落库或"任务创建中"标记出现后消失; 等待期间按软警告间隔产出心跳事件。
        就绪的会话对象写入 ``result["session"]``, 未就绪保持 None。

        Args:
            session_id: 会话 ID
            stale_task_id: 本轮开始前的旧 task_id
            message_event: 本轮用户消息事件(读取其 id 检测本轮错误)
            warning_text: 等待期间的心跳文案
            result: 结果容器, 就绪时写入 session

        Yields:
            等待期间的软警告心跳事件
        """
        result["session"] = None
        _wait_start = time.time()
        # 进入等待立即发首条软警告: 心跳不持久化DB,刷新/重连后
        # 界面无任何进度反馈(会话2f92922e反馈"刷新后思考中提示消失"),
        # 首条即时补位,后续按_TASK_SOFT_WARNING_TIMEOUT间隔滚动更新。
        yield _make_heartbeat_warning(warning_text)
        _last_warning = 0.0
        _marker_seen = False
        while time.time() - _wait_start < _CREATE_TASK_TIMEOUT:
            await asyncio.sleep(_TASK_POLL_INTERVAL)
            uow = self._uow_factory()
            async with uow:
                latest = await uow.session.get_by_id(session_id)
            if not latest:
                break
            if latest.task_id and latest.task_id != stale_task_id:
                result["session"] = latest
                break
            # 创建期同步失败感知: Bot 停用/权限撤回等在后台任务
            # 创建前即抛错,标记可能在首次轮询前已写入并清除,
            # 仅靠"标记曾出现后消失"会一直等到超时(实测约120s)。
            # 失败路径会先持久化 ErrorEvent 再置 COMPLETED,故检测
            # 本轮新增错误事件即可立即退出等待并补发该事件。
            if (
                    latest.status == SessionStatus.COMPLETED
                    and message_event.id
            ):
                async with self._uow_factory() as fail_uow:
                    round_failed = await self._has_new_round_error(
                        fail_uow, session_id, message_event.id,
                    )
                if round_failed:
                    logger.warning(
                        f"session[{session_id}] creation-stage failure persisted, exiting wait immediately"
                    )
                    break
            if await self._is_task_creating(session_id):
                _marker_seen = True
            elif _marker_seen:
                logger.warning(
                    f"session[{session_id}] background task creation marker disappeared and new task not ready,"
                    f" creation failed or was stopped this round, exiting wait"
                )
                break
            # 60秒软警告(等待文案按问题类型区分)
            _elapsed = time.time() - _wait_start
            if _elapsed - _last_warning >= _TASK_SOFT_WARNING_TIMEOUT:
                yield _make_heartbeat_warning(warning_text)
                _last_warning = _elapsed

    async def _wait_for_reconnect_task(
            self,
            session_id: str,
            remaining: float,
            result: Dict[str, Optional[Session]],
    ) -> AsyncGenerator[BaseEvent, None]:
        """SSE 重连等待后台任务把 task_id 落库

        等待期间按软警告间隔产出心跳事件, 避免刷新/重连后界面长时间空白;
        就绪的会话对象写入 ``result["session"]``。

        Args:
            session_id: 会话 ID
            remaining: 最长等待秒数
            result: 结果容器, task_id 落库时写入 session

        Yields:
            等待期间的软警告心跳事件
        """
        result["session"] = None
        _reconnect_start = time.time()
        # 等待文案按会话最近用户消息判定工作语言(续接消息回溯历史)
        warning_text = status_text(
            "prepare_env",
            await resolve_session_working_language(self._uow_factory, session_id),
        )
        # 进入等待立即发首条软警告(与_wait_for_task同因):
        # 刷新后心跳丢失,60s静默期界面无任何反馈
        yield _make_heartbeat_warning(warning_text)
        _reconnect_last_warning = 0.0
        while time.time() - _reconnect_start < remaining:
            await asyncio.sleep(_TASK_POLL_INTERVAL)
            uow = self._uow_factory()
            async with uow:
                latest = await uow.session.get_by_id(session_id)
            if not latest:
                break
            if latest.task_id:
                result["session"] = latest
                break
            if latest.status == SessionStatus.COMPLETED:
                break
            _rc_elapsed = time.time() - _reconnect_start
            if _rc_elapsed - _reconnect_last_warning >= _TASK_SOFT_WARNING_TIMEOUT:
                yield _make_heartbeat_warning(warning_text)
                _reconnect_last_warning = _rc_elapsed
