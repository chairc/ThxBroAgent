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

"""会话聊天路由 - SSE流式聊天与断连恢复

路由拆分: 从session_routes.py拆出,职责单一聚焦聊天SSE流。
- POST /sessions/{session_id}/chat: 发起聊天请求,SSE流式返回事件
- 内部支持SSE标准Last-Event-ID header实现断连恢复
"""
import logging
from datetime import datetime, timezone
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, Request as FastAPIRequest
from sse_starlette import EventSourceResponse, ServerSentEvent

from app.application.agents.service import AgentService
from app.application.sessions.lifecycle.service import SessionService
from app.core.security import get_current_user_id
from app.core.metrics import sse_connected, sse_disconnected
from app.interfaces.schemas.sessions.event import EventMapper
from app.interfaces.schemas.sessions.session import ChatRequest
from app.bootstrap.wiring.agents import get_agent_service
from app.bootstrap.wiring.sessions import get_session_service

from app.interfaces.http.sessions._session_common import SSE_HEARTBEAT_INTERVAL, _validate_session_ownership

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sessions", tags=["会话模块"])

# AP: 桌面客户端UA标记(Z1期main.js setUserAgent追加"<标记>/<ver>"),
# 浏览器请求无此标记——会话客户端来源识别通道, 驱动本机文件交付方式路由
_DESKTOP_UA_MARK = "App-Desktop"


@router.post(
    path="/{session_id}/chat",
    summary="向指定任务会话发起聊天请求",
    description="向指定任务会话发起聊天请求"
)
async def chat(
        session_id: str,
        request: ChatRequest,
        http_request: FastAPIRequest,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
        agent_service: AgentService = Depends(get_agent_service),
) -> EventSourceResponse:
    """处理对话请求

    Args:
        session_id: 会话 ID
        request: 请求对象
        http_request: HTTP 请求
        current_user_id: 当前用户 ID
        session_service: 会话服务
        agent_service: 智能体服务
    """
    await _validate_session_ownership(session_service, session_id, current_user_id)

    # 支持SSE标准Last-Event-ID header(浏览器自动携带) + 请求体event_id(兼容)
    last_event_id = http_request.headers.get("Last-Event-ID") or request.event_id

    # AP会话客户端来源识别: 桌面壳UA含桌面客户端标记(交付方式按来源路由)
    user_agent = http_request.headers.get("user-agent", "")
    client_origin = "desktop" if _DESKTOP_UA_MARK in user_agent else "web"

    async def event_generator() -> AsyncGenerator[ServerSentEvent, None]:
        # 1.断连恢复: 先补发断连期间的事件(从session.events中按ID恢复)
        """事件生成器
        """
        replay_last_id = last_event_id
        if last_event_id:
            async for event in agent_service.replay_missed_events(session_id, last_event_id):
                sse_event = EventMapper.event_to_sse_event(event)
                if sse_event:
                    yield ServerSentEvent(
                        event=sse_event.event,
                        data=sse_event.data.model_dump_json(),
                        id=event.id,
                    )
                replay_last_id = event.id

        # 2.接入实时流: 用replay最后的ID作为latest_event_id,避免与补发事件重复
        async for event in agent_service.chat(
                session_id=session_id,
                message=request.message,
                attachments=request.attachments,
                latest_event_id=replay_last_id,
                # 客户端时间戳按UTC解释并去掉tzinfo, 与仓库 naive UTC 时间基准一致
                timestamp=(
                    datetime.fromtimestamp(request.timestamp, tz=timezone.utc).replace(tzinfo=None)
                    if request.timestamp else None
                ),
                local_approval_mode=request.local_approval_mode,
                local_workspace_dirs=request.local_workspace_dirs,
                skill_ids=request.skill_ids,
                model_id=request.model_id,
                client_origin=client_origin,
                # P1-3: 仅用户路由允许"忙碌入队"; 开关关闭时该参数不产生任何行为
                enqueue_on_busy=True,
        ):
            sse_event = EventMapper.event_to_sse_event(event)
            if sse_event:
                yield ServerSentEvent(
                    event=sse_event.event,
                    data=sse_event.data.model_dump_json(),
                    id=event.id,
                )

    async def _tracked_stream():
        # T4.1: SSE活跃连接数采集(generator生命周期即连接生命周期)
        sse_connected("chat")
        try:
            async for event in event_generator():
                yield event
        finally:
            sse_disconnected("chat")

    return EventSourceResponse(_tracked_stream(), ping=SSE_HEARTBEAT_INTERVAL)