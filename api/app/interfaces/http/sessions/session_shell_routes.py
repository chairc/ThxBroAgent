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

"""会话Shell路由 - Shell输出读取

路由拆分: 从session_routes.py拆出,聚焦会话Shell输出读取职责。
- POST /sessions/{session_id}/shell: 读取会话Shell输出内容
"""
import logging

from fastapi import APIRouter, Depends

from app.application.sessions.lifecycle.service import SessionService
from app.core.security import get_current_user_id
from app.domain.sessions.models.session import ShellReadResponse
from app.interfaces.schemas import Response
from app.interfaces.schemas.sessions.session import ShellReadRequest
from app.bootstrap.wiring.sessions import get_session_service

from app.interfaces.http.sessions._session_common import _validate_session_ownership

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sessions", tags=["会话模块"])


@router.post(
    path="/{session_id}/shell",
    response_model=Response[ShellReadResponse],
    summary="查看会话的shell内容输出",
    description="传递指定会话id与shell会话标识，查看shell内容输出",
)
async def read_shell_output(
        session_id: str,
        request: ShellReadRequest,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[ShellReadResponse]:
    # 超管与平台管理员跨用户只读放行(用户管理→查看会话详情场景)
    """读取Shell 输出

    Args:
        session_id: 会话 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    await _validate_session_ownership(
        session_service, session_id, current_user_id,
        allow_cross_user_read=True,
    )
    result = await session_service.read_shell_output(session_id, request.session_id)
    return Response.success(
        msg="获取Shell内容输出结果成功",
        data=result,
    )