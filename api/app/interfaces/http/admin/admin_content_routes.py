#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""管理端内容治理路由(M3): 用户记忆/技能跨用户总览与处置

路由前缀: /admin/content, tags=["管理端-内容治理"]
鉴权: require_admin(平台管理员)
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.domain.identity.models.user import User
from app.interfaces.http.admin.admin_routes import require_admin
from app.interfaces.schemas import Response
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/content", tags=["管理端-内容治理"])


@router.get(path="/memories", summary="用户记忆总览(跨用户, 治理视角)")
async def list_all_memories(_admin: User = Depends(require_admin)):
    """列出全部用户长期记忆

    Args:
        _admin: 当前管理员用户（依赖注入）
    """
    async with get_uow() as uow:
        memories = await uow.user_memory.list_all(limit=500)
    items = [
        {
            "memory_id": m.id, "user_id": m.user_id, "content": m.content,
            "category": m.category, "status": m.status,
            "source_session_id": m.source_session_id,
            "updated_at": m.updated_at.isoformat() if m.updated_at else None,
        }
        for m in memories
    ]
    return Response.success(data={"memories": items, "total": len(items)})


@router.post(path="/memories/{memory_id}/archive", summary="归档用户记忆(治理处置)")
async def archive_memory(
        memory_id: str,
        _admin: User = Depends(require_admin),
):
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
async def list_all_skills(_admin: User = Depends(require_admin)):
    """列出全部个人技能

    Args:
        _admin: 当前管理员用户（依赖注入）
    """
    async with get_uow() as uow:
        skills, _total = await uow.skill_catalog.list_skills(
            viewer_user_id="", is_admin=True, scope="personal", page=1, page_size=1000,
        )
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
    return Response.success(data={"skills": items, "total": len(items)})


@router.post(path="/skills/{skill_id}/archive", summary="归档个人技能(治理处置)")
async def archive_skill(
        skill_id: str,
        _admin: User = Depends(require_admin),
):
    """归档指定技能

    Args:
        skill_id: 技能 ID
    """
    async with get_uow() as uow:
        archived = await uow.skill_catalog.archive_skill(skill_id)
    if not archived:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Skill not found")
    return Response.success(msg="已归档")
