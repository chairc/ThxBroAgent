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

"""会话排队执行接口(P1-3)

开关关闭时查询/取消均返回 404: 关闭态不暴露任何新能力, 前端零请求。
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response as FastAPIResponse, status

from app.application.agents.queued_execution.service import QueuedExecutionService
from app.core.security import get_current_user_id
from app.domain.sessions.models.session_queue import build_preview
from app.interfaces.schemas import Response
from app.interfaces.schemas.sessions.session_queue import QueuedItemView, SessionQueueView
from app.bootstrap.wiring.queue import get_queued_execution_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/sessions", tags=["会话排队"])


@router.get("/{session_id}/queue", response_model=Response[SessionQueueView])
async def get_session_queue(
        session_id: str,
        user_id: str = Depends(get_current_user_id),
        service: Optional[QueuedExecutionService] = Depends(get_queued_execution_service),
):
    """查看该会话排队状态(位次/预览/上限)

    Args:
        session_id: 会话 ID
        user_id: 用户 ID
        service: 服务对象
    """
    if service is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    items = await service.list_for_session(session_id, user_id)
    views = [
        QueuedItemView(
            id=item.id,
            position=index + 1,
            status=item.status.value,
            preview=build_preview(item.payload.message),
            created_at=item.created_at,
            attempts=item.attempts,
        )
        for index, item in enumerate(items)
    ]
    return Response.success(SessionQueueView(
        enabled=True, limits=service.limits, items=views,
    ))


@router.delete("/{session_id}/queue/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_queued_item(
        session_id: str,
        item_id: str,
        user_id: str = Depends(get_current_user_id),
        service: Optional[QueuedExecutionService] = Depends(get_queued_execution_service),
):
    """取消单条排队消息: 已开始执行(409)不可取消; 不存在/非本人 404

    Args:
        session_id: 会话 ID
        item_id: 条目 ID
        user_id: 用户 ID
        service: 服务对象
    """
    if service is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    result = await service.cancel(session_id, user_id, item_id)
    if result == "not_found":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    if result == "not_cancelable":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Already running")
    return FastAPIResponse(status_code=status.HTTP_204_NO_CONTENT)