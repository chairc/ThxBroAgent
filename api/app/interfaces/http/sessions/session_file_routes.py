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

"""会话文件路由 - 文件列表与文件内容读取

路由拆分: 从session_routes.py拆出,聚焦会话沙箱文件读取职责。
- GET  /sessions/{session_id}/files: 获取会话文件列表(交付文件优先排序)
- POST /sessions/{session_id}/file:   读取沙箱中指定文件内容
"""
import logging

from fastapi import APIRouter, Depends

from app.application.sessions.lifecycle.service import SessionService
from app.core.security import get_current_user_id
from app.domain.sessions.models.session import FileReadResponse
from app.interfaces.schemas import Response
from app.interfaces.schemas.sessions.session import (
    GetSessionFilesResponse,
    FileReadRequest,
)
from app.bootstrap.wiring.sessions import get_session_service

from app.interfaces.http.sessions._session_common import _validate_session_ownership

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sessions", tags=["会话模块"])


@router.get(
    path="/{session_id}/files",
    response_model=Response[GetSessionFilesResponse],
    summary="获取指定任务会话文件列表信息",
    description="获取指定任务会话文件列表信息",
)
async def get_session_files(
        session_id: str,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[GetSessionFilesResponse]:
    # 超管与平台管理员跨用户只读放行(用户管理→查看会话详情场景)
    """获取会话文件

    Args:
        session_id: 会话 ID
        current_user_id: 当前用户 ID
        session_service: 会话服务
    """
    await _validate_session_ownership(
        session_service, session_id, current_user_id,
        allow_cross_user_read=True,
    )
    files = await session_service.get_session_files(session_id)
    return Response.success(
        msg="获取会话文件列表成功",
        data=GetSessionFilesResponse(files=files)
    )


@router.post(
    path="/{session_id}/file",
    response_model=Response[FileReadResponse],
    summary="查看会话沙箱中指定文件的内容",
    description="根据传递的会话id+文件路径查看沙箱中文件的内容信息"
)
async def read_file(
        session_id: str,
        request: FileReadRequest,
        current_user_id: str = Depends(get_current_user_id),
        session_service: SessionService = Depends(get_session_service),
) -> Response[FileReadResponse]:
    # 超管与平台管理员跨用户只读放行(用户管理→查看会话详情场景)
    """读取文件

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
    result = await session_service.read_file(session_id, request.filepath)
    return Response.success(
        msg="获取会话文件内容成功",
        data=result
    )