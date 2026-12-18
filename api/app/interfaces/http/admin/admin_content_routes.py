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

"""管理端内容治理路由(M3): 用户记忆/技能跨用户总览与处置

路由前缀: /admin/content, tags=["管理端-内容治理"]
鉴权: 路由策略 admin.content.governance.read / admin.content.governance.write（全局权限依赖）
"""
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status

from app.application.admin.models import PaginationMeta
from app.interfaces.schemas import Response
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/content", tags=["管理端-内容治理"])


@router.get(path="/memories", summary="用户记忆总览(跨用户, 治理视角)")
async def list_all_memories(
        page: Optional[int] = Query(default=None, ge=1, description="页码(从1开始,不传则返回前500条)"),
        page_size: Optional[int] = Query(default=None, ge=1, le=100, description="每页数量(1-100)"),
        active_only: bool = Query(default=False, description="是否仅返回启用记录"),
):
    """列出全部用户长期记忆

    Args:
        page: 页码（不传则返回前 500 条，保持兼容）
        page_size: 每页数量
        active_only: 是否仅返回启用记录
    """
    async with get_uow() as uow:
        if page is not None or page_size is not None:
            current_page = page or 1
            size = page_size or 20
            total = await uow.user_memory.count_all(active_only=active_only)
            memories = await uow.user_memory.list_all(
                limit=size, offset=(current_page - 1) * size, active_only=active_only,
            )
            pagination = PaginationMeta(
                page=current_page,
                page_size=size,
                total=total,
                total_pages=max(1, (total + size - 1) // size),
            )
        else:
            memories = await uow.user_memory.list_all(limit=500, active_only=active_only)
            total = len(memories)
            pagination = None
    items = [
        {
            "memory_id": m.id, "user_id": m.user_id, "content": m.content,
            "category": m.category, "status": m.status,
            "source_session_id": m.source_session_id,
            "updated_at": m.updated_at.isoformat() if m.updated_at else None,
        }
        for m in memories
    ]
    return Response.success(data={
        "memories": items,
        "total": total,
        "pagination": pagination.model_dump() if pagination else None,
    })


@router.post(path="/memories/{memory_id}/archive", summary="归档用户记忆(治理处置)")
async def archive_memory(memory_id: str):
    """归档指定长期记忆

    Args:
        memory_id: 记忆 ID
    """
    async with get_uow() as uow:
        archived = await uow.user_memory.archive_any(memory_id)
    if not archived:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")
    return Response.success(msg="已归档")


@router.get(path="/skills", summary="个人技能总览(跨用户, 治理视角)")
async def list_all_skills(
        page: Optional[int] = Query(default=None, ge=1, description="页码(从1开始,不传则返回前100条)"),
        page_size: Optional[int] = Query(default=None, ge=1, le=100, description="每页数量(1-100)"),
        active_only: bool = Query(default=False, description="是否仅返回启用技能"),
):
    """列出全部个人技能

    Args:
        page: 页码（不传则返回前 100 条，保持兼容）
        page_size: 每页数量
        active_only: 是否仅返回启用技能
    """
    pagination = None
    async with get_uow() as uow:
        if page is not None or page_size is not None:
            current_page = page or 1
            size = page_size or 20
            skills, total = await uow.skill_catalog.list_skills(
                viewer_user_id="", is_admin=True, scope="personal",
                include_disabled=not active_only,
                page=current_page, page_size=size,
            )
            pagination = PaginationMeta(
                page=current_page,
                page_size=size,
                total=total,
                total_pages=max(1, (total + size - 1) // size),
            )
        else:
            skills, _total = await uow.skill_catalog.list_skills(
                viewer_user_id="", is_admin=True, scope="personal",
                include_disabled=not active_only,
                page=1, page_size=100,
            )
            total = len(skills)
    items = [
        {
            "skill_id": s.id, "user_id": s.owner_user_id, "name": s.name,
            "description": s.description,
            "status": "enabled" if s.enabled else "disabled",
            "source_session_id": s.source_session_id,
            "updated_at": s.updated_at.isoformat() if s.updated_at else None,
        }
        for s in skills
    ]
    return Response.success(data={
        "skills": items,
        "total": total,
        "pagination": pagination.model_dump() if pagination else None,
    })


@router.post(path="/skills/{skill_id}/archive", summary="归档个人技能(治理处置)")
async def archive_skill(skill_id: str):
    """归档指定技能

    Args:
        skill_id: 技能 ID
    """
    async with get_uow() as uow:
        archived = await uow.skill_catalog.archive_skill(skill_id)
    if not archived:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Skill not found")
    return Response.success(msg="已归档")
