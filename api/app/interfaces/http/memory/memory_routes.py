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

"""用户长期记忆路由(L2, 双形态升级方案轨道三M1) - 我的记忆页管理

路由前缀: /memories, tags=["用户记忆模块"]
鉴权: 全部端点 Depends(get_current_user_id), 属主过滤服务端强制
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.application.memory.user.service import UserMemoryService
from app.core.security import get_current_user_id
from app.domain.memory.models.user_memory import UserMemory
from app.interfaces.schemas import Response, as_utc
from app.interfaces.schemas.memory.user_memory import (
    CreateUserMemoryResponse,
    DeleteUserMemoryResponse,
    ListUserMemoryResponse,
    UserMemoryCreateRequest,
    UserMemoryItem,
)
from app.bootstrap.wiring.memory import get_user_memory_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/memories", tags=["用户记忆模块"])


def _to_item(memory: UserMemory) -> UserMemoryItem:
    """记忆领域模型→Schema(时间字段统一经 as_utc 补UTC标识)"""
    return UserMemoryItem(
        memory_id=memory.id,
        content=memory.content,
        category=memory.category,
        source_session_id=memory.source_session_id,
        memory_scope=memory.memory_scope,
        project_id=memory.project_id,
        created_at=as_utc(memory.created_at),
        updated_at=as_utc(memory.updated_at),
    )


@router.get(
    path="",
    response_model=Response[ListUserMemoryResponse],
    summary="我的长期记忆列表",
)
async def list_memories(
        current_user_id: str = Depends(get_current_user_id),
        service: UserMemoryService = Depends(get_user_memory_service),
) -> Response[ListUserMemoryResponse]:
    """列出记忆

    Args:
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    memories = await service.list_memories(current_user_id)
    return Response.success(
        data=ListUserMemoryResponse(
            memories=[_to_item(m) for m in memories],
            total=len(memories),
        )
    )


@router.post(
    path="",
    response_model=Response[CreateUserMemoryResponse],
    summary="手动新增长期记忆",
)
async def create_memory(
        request: UserMemoryCreateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: UserMemoryService = Depends(get_user_memory_service),
) -> Response[CreateUserMemoryResponse]:
    """创建记忆

    Args:
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    created, message = await service.save(
        user_id=current_user_id,
        content=request.content,
        category=request.category,
    )
    if not created:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=message,
        )
    return Response.success(
        msg=message,
        data=CreateUserMemoryResponse(created=True),
    )


@router.delete(
    path="/{memory_id}",
    response_model=Response[DeleteUserMemoryResponse],
    summary="删除长期记忆(软删)",
)
async def delete_memory(
        memory_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: UserMemoryService = Depends(get_user_memory_service),
) -> Response[DeleteUserMemoryResponse]:
    """删除记忆

    Args:
        memory_id: 记忆 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    deleted = await service.archive(current_user_id, memory_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found or you are not allowed to operate on it",
        )
    return Response.success(
        msg="记忆已删除",
        data=DeleteUserMemoryResponse(memory_id=memory_id, deleted=True),
    )