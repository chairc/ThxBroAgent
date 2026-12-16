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

"""用户设置路由：ThxBro 回复风格与人设

设置-个性化的服务端读写入口。两条路由都强制登录，用户 ID 只取自令牌，
只能读写本人设置。
"""
from fastapi import APIRouter, Depends

from app.application.identity.preferences.service import AssistantStyleService
from app.bootstrap.wiring.identity import get_assistant_style_service
from app.core.security import get_current_user_id
from app.interfaces.schemas.base import Response
from app.interfaces.schemas.identity.assistant_style import (
    AssistantStyleResponse,
    AssistantStyleUpdateRequest,
)

router = APIRouter(prefix="/user-settings", tags=["用户设置"])


@router.get(
    path="/assistant-style",
    response_model=Response[AssistantStyleResponse],
    summary="获取助理风格设置",
    description="返回当前登录用户的回复语气与人设；未保存过时返回默认值",
)
async def get_assistant_style(
        current_user_id: str = Depends(get_current_user_id),
        service: AssistantStyleService = Depends(get_assistant_style_service),
) -> Response[AssistantStyleResponse]:
    """读取当前用户的助理风格设置

    Args:
        current_user_id: 当前用户 ID
        service: 助理风格设置服务
    """
    style = await service.get(current_user_id)
    return Response.success(data=AssistantStyleResponse.from_domain(style))


@router.put(
    path="/assistant-style",
    response_model=Response[AssistantStyleResponse],
    summary="更新助理风格设置",
    description="按传入字段更新回复语气与人设；缺省字段保持原值，非法取值返回 400",
)
async def update_assistant_style(
        request: AssistantStyleUpdateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: AssistantStyleService = Depends(get_assistant_style_service),
) -> Response[AssistantStyleResponse]:
    """更新当前用户的助理风格设置

    Args:
        request: 待更新字段
        current_user_id: 当前用户 ID
        service: 助理风格设置服务
    """
    style = await service.update(current_user_id, request.model_dump(exclude_none=True))
    return Response.success(data=AssistantStyleResponse.from_domain(style))
