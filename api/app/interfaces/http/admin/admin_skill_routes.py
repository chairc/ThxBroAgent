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

"""管理端系统技能路由(C4技能自服务): 列表/启停/在线编辑/效果回流统计

路由前缀: /admin/skills, tags=["管理端-系统技能"]
鉴权: 路由策略 admin.skill.read / admin.skill.write（审核路由为
admin.content.review.read / admin.content.review.write，全局权限依赖）

写操作链路: 写SKILL.md → SkillService.refresh(双层指南缓存) →
SkillsPromptCache.refresh(提示词索引热更新), 变更即时生效无需重启。
"""
import json
import logging
import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.application.skills.service import SkillAccessError, SkillCatalogService
from app.domain.skills.models.skill import Skill
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import get_current_user
from app.interfaces.schemas import Response
from app.bootstrap.wiring.skills import get_skill_catalog_service, get_skill_service
from app.infrastructure.storage.postgres import get_uow
from app.core.i18n import localized

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/skills", tags=["管理端-系统技能"])

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
_IMPORT_REPORT_PATH = os.path.join(_PROJECT_ROOT, "data", "skill_import_report.json")


class UpdateSkillContentRequest(BaseModel):
    """在线编辑SKILL.md正文请求"""
    content: str = Field(..., min_length=1, description="SKILL.md正文(Markdown)")


class ReviewSkillRequest(BaseModel):
    """技能审核请求(通过可附说明, 驳回必须填原因)"""
    reason: str = Field("", max_length=500, description="审核说明/驳回原因")


def _to_skill_item(skill: Skill) -> dict:
    """Skill领域模型→管理端列表条目"""
    return {
        "skill_id": skill.skill_id,
        "version_id": skill.version_id,
        "name": skill.name,
        "description": skill.description,
        "category": skill.category or "",
        "enabled": skill.enabled,
        "gating_reason": skill.gating_reason or "",
        "keywords": skill.keywords or [],
        "file_extensions": skill.file_extensions or [],
        "version": skill.version or "",
    }


def _to_skill_item_from_record(skill) -> dict:
    """统一技能记录→管理端条目(发布操作返回)"""
    return {
        "skill_id": skill.id,
        "version_id": skill.current_version_id,
        "name": skill.name,
        "description": skill.description,
        "category": skill.category or "",
        "enabled": skill.enabled,
        "gating_reason": "",
        "keywords": skill.keywords or [],
        "file_extensions": skill.file_extensions or [],
        "version": str(skill.current_version_no or ""),
        "status": skill.status,
    }


@router.get(path="", summary="系统技能列表(分页/搜索, 含停用, 治理视角)")
async def list_system_skills(
        q: str = "",
        page: int = Query(1, ge=1),
        page_size: int = Query(12, ge=1, le=100),
        skill_service=Depends(get_skill_service),
):
    """分页查询系统技能

    Args:
        q: 搜索关键词
        page: 页码
        page_size: 每页数量
    """
    skills, total = await skill_service.admin_list_skills_paged(
        page=page, page_size=page_size, q=q,
    )
    items = [_to_skill_item(s) for s in skills]
    return Response.success(data={
        "skills": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.get(path="/usage-stats", summary="技能使用统计(C4效果回流, 使用次数降序)")
async def list_skill_usage_stats():
    """查询技能使用统计"""
    async with get_uow() as uow:
        stats = await uow.skill_usage.list_stats(limit=20)
    items = [
        {
            "skill_name": s.skill_name,
            "uses": s.uses,
            "tool_success_rate": round(s.tool_success_rate, 3),
            "session_done_rate": round(s.session_done_rate, 3),
        }
        for s in stats
    ]
    return Response.success(data={"stats": items})


@router.get(path="/catalog/usage-stats", summary="技能使用统计(按稳定技能ID聚合)")
async def list_catalog_usage_stats(
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """查询技能目录使用统计

    Args:
        service: 应用服务（依赖注入）
    """
    return Response.success(data={"stats": await service.usage_stats()})


@router.get(path="/import-report", summary="技能迁移导入报告")
async def get_import_report():
    """读取技能导入报告"""
    if not os.path.isfile(_IMPORT_REPORT_PATH):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The migration report does not exist, run scripts/migrate_skills_to_db.py first",
        )
    with open(_IMPORT_REPORT_PATH, "r", encoding="utf-8") as f:
        report = json.load(f)
    return Response.success(data=report)


def _to_review_item(skill) -> dict:
    """公开审核队列条目(属主提交转公开的 personal 技能)"""
    return {
        "skill_id": skill.id,
        "name": skill.name,
        "description": skill.description,
        "owner_user_id": skill.owner_user_id,
        "scope": skill.scope,
        "status": skill.status,
        "review_status": skill.review_status,
        "review_reason": skill.review_reason,
        "submitted_at": skill.submitted_at.isoformat() if skill.submitted_at else None,
        "updated_at": skill.updated_at.isoformat() if skill.updated_at else None,
    }


@router.get(path="/reviews", summary="公开技能审核队列(默认待审)")
async def list_skill_reviews(
        review_status: str = Query("pending", pattern="^(pending|approved|rejected)$"),
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """分页查询技能审核列表

    Args:
        review_status: 审核状态筛选
        page: 页码
        page_size: 每页数量
    """
    skills, total = await service.list_reviews(review_status, page, page_size)
    return Response.success(data={
        "skills": [_to_review_item(s) for s in skills],
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.post(path="/reviews/{skill_id}/approve", summary="审核通过: 公开技能并对他人可见")
async def approve_skill_review(
        skill_id: str,
        request: ReviewSkillRequest,
        current_user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """通过技能审核

    Args:
        skill_id: 技能 ID
    """
    try:
        skill = await service.review(current_user.id, skill_id, approve=True, reason=request.reason)
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return Response.success(msg="已通过审核", data=_to_review_item(skill))


@router.post(path="/reviews/{skill_id}/reject", summary="审核驳回: 记录原因并回退为个人技能")
async def reject_skill_review(
        skill_id: str,
        request: ReviewSkillRequest,
        current_user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """驳回技能审核

    Args:
        skill_id: 技能 ID
    """
    try:
        skill = await service.review(current_user.id, skill_id, approve=False, reason=request.reason)
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return Response.success(msg="已驳回并通知作者", data=_to_review_item(skill))


@router.get(path="/{skill_id}/versions", summary="系统技能版本历史")
async def list_system_skill_versions(
        skill_id: str,
        current_user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """列出版本历史

    Args:
        skill_id: 技能 ID
    """
    try:
        versions = await service.list_versions(current_user.id, skill_id, is_admin=True)
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return Response.success(data={
        "skill_id": skill_id,
        "versions": [
            {
                "version_id": v.id, "version_no": v.version_no,
                "content_hash": v.content_hash, "change_note": v.change_note,
                "review_status": v.review_status,
                "created_at": v.created_at.isoformat() if v.created_at else None,
            }
            for v in versions
        ],
        "total": len(versions),
    })


@router.get(path="/{skill_id}/versions/{version_id}", summary="系统技能版本详情")
async def get_system_skill_version(
        skill_id: str,
        version_id: str,
        current_user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """读取指定版本详情

    Args:
        skill_id: 技能 ID
        version_id: 版本 ID
    """
    try:
        version = await service.get_version(current_user.id, skill_id, version_id, is_admin=True)
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return Response.success(data={
        "version_id": version.id, "skill_id": version.skill_id,
        "version_no": version.version_no, "content": version.content,
        "content_hash": version.content_hash, "change_note": version.change_note,
        "review_status": version.review_status,
        "created_at": version.created_at.isoformat() if version.created_at else None,
    })


@router.post(path="/{skill_id}/publish", summary="发布技能版本(状态published并启用)")
async def publish_skill(
        skill_id: str,
        current_user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """发布技能版本

    Args:
        skill_id: 技能 ID
    """
    try:
        skill = await service.publish(current_user.id, skill_id, is_admin=True)
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return Response.success(msg="已发布", data=_to_skill_item_from_record(skill))


@router.get(path="/{name}/content", summary="读取SKILL.md正文(在线编辑预填)")
async def get_system_skill_content(
        name: str,
        skill_service=Depends(get_skill_service),
):
    """读取系统技能正文

    Args:
        name: 技能名
    """
    content = await skill_service.admin_get_content(name)
    if content is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=localized("Skill [{name}] not found", name=name))
    return Response.success(data={"name": name, "content": content})


@router.post(path="/{name}/enable", summary="启用系统技能(写SKILL.md+缓存热更新)")
async def enable_system_skill(
        name: str,
        skill_service=Depends(get_skill_service),
):
    """启用系统技能

    Args:
        name: 技能名
    """
    return await _set_skill_enabled(name, True, skill_service)


@router.post(path="/{name}/disable", summary="停用系统技能(写SKILL.md+缓存热更新)")
async def disable_system_skill(
        name: str,
        skill_service=Depends(get_skill_service),
):
    """停用系统技能

    Args:
        name: 技能名
    """
    return await _set_skill_enabled(name, False, skill_service)


async def _set_skill_enabled(name: str, enabled: bool, skill_service) -> Response:
    """启停共用实现: 写文件+双层缓存刷新, 失败返回404"""
    skill: Optional[Skill] = await skill_service.admin_set_enabled(name, enabled)
    if skill is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=localized("Skill [{name}] does not exist or the file could not be written", name=name),
        )
    action = "启用" if enabled else "停用"
    logger.info(f"Admin {'enabled' if enabled else 'disabled'} system skill [{name}]")
    return Response.success(msg=f"已{action}技能[{name}]", data=_to_skill_item(skill))


@router.post(path="/{name}/content", summary="在线编辑SKILL.md正文(frontmatter保留)")
async def update_system_skill_content(
        name: str,
        request: UpdateSkillContentRequest,
        skill_service=Depends(get_skill_service),
):
    """更新系统技能正文

    Args:
        name: 技能名
    """
    skill: Optional[Skill] = await skill_service.admin_update_content(name, request.content)
    if skill is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=localized("Skill [{name}] does not exist or the file could not be written", name=name),
        )
    logger.info(f"Admin edited system skill [{name}] content ({len(request.content)} chars)")
    return Response.success(msg=f"技能[{name}]正文已更新", data=_to_skill_item(skill))
