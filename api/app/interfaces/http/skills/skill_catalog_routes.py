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

"""技能中心路由 - 统一技能列表/详情/版本/安装/收藏/上传/对话提炼

路由前缀: /skills, tags=["技能中心"]
鉴权: 全部端点 Depends(get_current_user), 服务端强制属主/管理员校验
系统技能治理仍走 /admin/skills(管理员)

口径说明:
- 统计展示"安装量/收藏数", 不存在客户端下载行为, 不使用"下载量"
- 对话提炼仅生成草稿, 保存前必须经用户确认
"""
import io
import json
import logging
import zipfile
from typing import List, Optional, Tuple

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from app.application.skills.service import (
    SkillAccessError,
    SkillCatalogService,
    SkillForbiddenError,
)
from app.core.i18n import localized
from app.domain.skills.models.skill_catalog import SkillRecord, SkillStats, SkillUserState
from app.domain.identity.models.user import User, UserRole
from app.interfaces.schemas import Response, as_utc
from app.interfaces.schemas.skills.skill_catalog import (
    CreateSkillRequest,
    EnableSkillRequest,
    ExtractDraftRequest,
    ExtractDraftResponse,
    FavoriteSkillResponse,
    InstallSkillResponse,
    ListAssetResponse,
    ListSkillResponse,
    ListVersionResponse,
    PackageParseResponse,
    RollbackResponse,
    SaveDraftRequest,
    SkillAssetItem,
    SkillItem,
    SkillStateItem,
    SkillStatsItem,
    SkillVersionItem,
    UpdateSkillRequest,
)
from app.bootstrap.wiring.skills import get_skill_catalog_service
from app.interfaces.http.dependencies import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/skills", tags=["技能中心"])

_MAX_PACKAGE_BYTES = 20 * 1024 * 1024


def _is_admin(user: User) -> bool:
    return user.role in (UserRole.SUPER_ADMIN, UserRole.ADMIN)


def _access_error(error: SkillAccessError) -> HTTPException:
    """无权限返回 403，不存在/不可见返回 404"""
    code = (
        status.HTTP_403_FORBIDDEN
        if isinstance(error, SkillForbiddenError)
        else status.HTTP_404_NOT_FOUND
    )
    return HTTPException(status_code=code, detail=str(error))


def _stats_item(stats: Optional[SkillStats]) -> SkillStatsItem:
    stats = stats or SkillStats()
    return SkillStatsItem(
        uses=stats.uses,
        tool_success_rate=round(stats.tool_success_rate, 3),
        session_done_rate=round(stats.session_done_rate, 3),
        installs=stats.installs,
        favorites=stats.favorites,
    )


def _state_item(state: Optional[SkillUserState]) -> SkillStateItem:
    if state is None:
        return SkillStateItem()
    return SkillStateItem(installed=state.installed, enabled=state.enabled, favorite=state.favorite)


def _to_item(
        skill: SkillRecord,
        stats: Optional[SkillStats] = None,
        state: Optional[SkillUserState] = None,
        with_content: bool = False,
) -> SkillItem:
    return SkillItem(
        skill_id=skill.id,
        name=skill.name,
        description=skill.description,
        category=skill.category,
        tags=skill.tags,
        keywords=skill.keywords,
        file_extensions=skill.file_extensions,
        scope=skill.scope,
        owner_user_id=skill.owner_user_id,
        source_type=skill.source_type,
        status=skill.status,
        visibility=skill.visibility,
        enabled=skill.enabled,
        current_version_no=skill.current_version_no,
        current_version_id=skill.current_version_id,
        source_session_id=skill.source_session_id,
        source_message_id=skill.source_message_id,
        content=skill.content if with_content else None,
        raw_content=skill.raw_content if with_content else None,
        review_status=skill.review_status,
        review_reason=skill.review_reason,
        reviewed_at=as_utc(skill.reviewed_at),
        submitted_at=as_utc(skill.submitted_at),
        stats=_stats_item(stats),
        state=_state_item(state),
        created_at=as_utc(skill.created_at),
        updated_at=as_utc(skill.updated_at),
    )


def _version_item(version, with_content: bool = False) -> SkillVersionItem:
    return SkillVersionItem(
        version_id=version.id,
        skill_id=version.skill_id,
        version_no=version.version_no,
        content=version.content if with_content else None,
        body=version.body if with_content else None,
        metadata=version.metadata,
        content_hash=version.content_hash,
        change_note=version.change_note,
        review_status=version.review_status,
        created_at=as_utc(version.created_at),
    )


def _asset_item(asset) -> SkillAssetItem:
    return SkillAssetItem(
        relative_path=asset.relative_path,
        media_type=asset.media_type,
        content_hash=asset.content_hash,
        size_bytes=asset.size_bytes,
    )


# ── 我的技能(静态路径需在 /{skill_id} 之前) ─────────────────

@router.get(path="/mine/created", response_model=Response[ListSkillResponse], summary="我创建的个人技能")
async def list_my_created(
        q: str = "",
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """列出我的已创建内容

    Args:
        q: 查询关键词
        page: 页码
        page_size: 每页数量
        user: 用户对象
        service: 服务对象
    """
    entries, total = await service.list_mine_entries(user.id, "created", page=page, page_size=page_size, q=q)
    return Response.success(data=ListSkillResponse(
        skills=[_to_item(e.skill, e.stats, e.state) for e in entries],
        total=total, page=page, page_size=page_size,
    ))


@router.get(path="/mine/installed", response_model=Response[ListSkillResponse], summary="我已安装的技能")
async def list_my_installed(
        q: str = "",
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """列出我的已安装技能

    Args:
        q: 查询关键词
        page: 页码
        page_size: 每页数量
        user: 用户对象
        service: 服务对象
    """
    entries, total = await service.list_mine_entries(user.id, "installed", page=page, page_size=page_size, q=q)
    return Response.success(data=ListSkillResponse(
        skills=[_to_item(e.skill, e.stats, e.state) for e in entries],
        total=total, page=page, page_size=page_size,
    ))


@router.get(path="/mine/favorites", response_model=Response[ListSkillResponse], summary="我已收藏的技能")
async def list_my_favorites(
        q: str = "",
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """列出我的收藏

    Args:
        q: 查询关键词
        page: 页码
        page_size: 每页数量
        user: 用户对象
        service: 服务对象
    """
    entries, total = await service.list_mine_entries(user.id, "favorites", page=page, page_size=page_size, q=q)
    return Response.success(data=ListSkillResponse(
        skills=[_to_item(e.skill, e.stats, e.state) for e in entries],
        total=total, page=page, page_size=page_size,
    ))


# ── 列表/创建 ─────────────────────────────────────────────

@router.get(path="", response_model=Response[ListSkillResponse], summary="技能列表(分页/搜索/筛选)")
async def list_skills(
        q: str = "",
        scope: str = "",
        source_type: str = "",
        category: str = "",
        tag: str = "",
        status: str = "",
        sort: str = Query("updated", pattern="^(updated|name)$"),
        include_disabled: bool = True,
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """列出技能

    Args:
        q: 查询关键词
        scope: 范围
        source_type: 来源类型
        category: 分类
        tag: 标签
        status: 状态
        sort: 排序方式
        include_disabled: 是否包含已禁用
        page: 页码
        page_size: 每页数量
        user: 用户对象
        service: 服务对象
    """
    entries, total = await service.list_skills(
        user.id, _is_admin(user), q=q, scope=scope, source_type=source_type,
        category=category, tag=tag, status=status, sort=sort,
        include_disabled=include_disabled, page=page, page_size=page_size,
    )
    return Response.success(data=ListSkillResponse(
        skills=[_to_item(e.skill, e.stats, e.state) for e in entries],
        total=total, page=page, page_size=page_size,
    ))


@router.post(path="", response_model=Response[SkillItem], summary="创建个人技能")
async def create_skill(
        request: CreateSkillRequest,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """创建技能

    Args:
        request: 请求对象
        user: 用户对象
        service: 服务对象
    """
    try:
        skill = await service.create_personal(
            user.id,
            name=request.name,
            description=request.description,
            content=request.content,
            category=request.category,
            tags=request.tags,
            keywords=request.keywords,
            file_extensions=request.file_extensions,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e)
    return Response.success(data=_to_item(skill, with_content=True), msg="技能已创建")


# ── 对话提炼 ─────────────────────────────────────────────

@router.post(path="/extract-draft", response_model=Response[ExtractDraftResponse], summary="从对话回答提炼技能草稿(不保存)")
async def extract_draft(
        request: ExtractDraftRequest,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """提取草稿

    Args:
        request: 请求对象
        user: 用户对象
        service: 服务对象
    """
    try:
        draft = await service.extract_draft(user.id, request.session_id, request.message_id)
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e)
    return Response.success(data=ExtractDraftResponse(**draft))


@router.post(path="/save-draft", response_model=Response[SkillItem], summary="用户确认后保存对话提炼技能")
async def save_draft(
        request: SaveDraftRequest,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    # 再次校验会话归属, 不信任前端提交的任意会话内容;
    # 仅校验归属不重跑LLM提炼(保存阶段草稿内容由用户确认, 无需二次提炼)
    """保存草稿

    Args:
        request: 请求对象
        user: 用户对象
        service: 服务对象
    """
    try:
        await service.assert_session_owned(user.id, request.session_id)
        skill = await service.create_personal(
            user.id,
            name=request.name,
            description=request.description,
            content=request.content,
            source_type="conversation_summary",
            source_session_id=request.session_id,
            source_message_id=request.message_id,
        )
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e)
    return Response.success(data=_to_item(skill, with_content=True), msg="技能已保存")


# ── 技能包上传 ───────────────────────────────────────────

def _package_root(paths: List[str]) -> str:
    """从 SKILL.md 路径推断包根目录前缀(如 myskill/SKILL.md → myskill/)"""
    for path in paths:
        normalized = normalize_relative_path(path)
        if normalized.rsplit("/", 1)[-1].lower() == "skill.md":
            return normalized.rsplit("/", 1)[0] + "/" if "/" in normalized else ""
    return ""


def normalize_relative_path(raw: str) -> str:
    """规范化相对路径

    Args:
        raw: 原始数据
    """
    path = (raw or "").replace("\\", "/").strip()
    while path.startswith("./"):
        path = path[2:]
    return path.lstrip("/")


def _strip_root(path: str, root: str) -> str:
    normalized = normalize_relative_path(path)
    if root and normalized.startswith(root):
        return normalized[len(root):]
    return normalized


def _read_zip_package(data: bytes) -> Tuple[str, List[Tuple[str, bytes]]]:
    """解析zip技能包, 返回(SKILL.md全文, [(相对路径, 字节)])"""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError(localized("Not a valid zip skill package"))
    names = [normalize_relative_path(i.filename) for i in archive.infolist() if not i.is_dir()]
    root = _package_root(names)
    entries: List[Tuple[str, bytes]] = []
    skill_md = ""
    total = 0
    with archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = _strip_root(info.filename, root)
            if not name:
                continue
            if info.file_size > _MAX_PACKAGE_BYTES:
                raise ValueError(localized("File inside the archive is too large: {name}", name=name))
            total += info.file_size
            if total > _MAX_PACKAGE_BYTES:
                raise ValueError(localized("The unpacked skill package exceeds the 20MB limit"))
            if len(entries) > 200:
                raise ValueError(localized("The skill package exceeds the 200 file limit"))
            content = archive.read(info)
            if name.rsplit("/", 1)[-1].lower() == "skill.md":
                skill_md = content.decode("utf-8", errors="replace")
                continue
            entries.append((name, content))
    return skill_md, entries


async def _read_package_upload(
        files: List[UploadFile], paths: Optional[str],
) -> Tuple[str, List[Tuple[str, bytes]]]:
    path_list: List[str] = []
    if paths:
        try:
            path_list = json.loads(paths)
        except json.JSONDecodeError:
            path_list = []
    if len(files) == 1 and (files[0].filename or "").lower().endswith(".zip"):
        data = await files[0].read()
        if len(data) > _MAX_PACKAGE_BYTES:
            raise ValueError(localized("The skill package exceeds the 20MB limit"))
        return _read_zip_package(data)

    raw_entries: List[Tuple[str, bytes]] = []
    total = 0
    for idx, upload in enumerate(files):
        rel = path_list[idx] if idx < len(path_list) else (upload.filename or "")
        data = await upload.read()
        total += len(data)
        if total > _MAX_PACKAGE_BYTES:
            raise ValueError(localized("The skill package exceeds the 20MB limit"))
        raw_entries.append((normalize_relative_path(rel), data))

    root = _package_root([p for p, _ in raw_entries])
    entries: List[Tuple[str, bytes]] = []
    skill_md = ""
    for rel, data in raw_entries:
        name = _strip_root(rel, root)
        if not name:
            continue
        if name.rsplit("/", 1)[-1].lower() == "skill.md":
            skill_md = data.decode("utf-8", errors="replace")
            continue
        entries.append((name, data))
    return skill_md, entries


async def _parse_upload(files: List[UploadFile], paths: Optional[str], service: SkillCatalogService):
    try:
        markdown, entries = await _read_package_upload(files, paths)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e)
    if not markdown:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The skill package is missing SKILL.md")
    return service.parse_package(markdown, entries), entries


@router.post(path="/package/parse", response_model=Response[PackageParseResponse], summary="解析并校验技能包(不保存)")
async def parse_package(
        files: List[UploadFile] = File(...),
        paths: Optional[str] = Form(None),
        _user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """解析技能包

    Args:
        files: 文件列表
        paths: 路径列表
        _user: 用户对象
        service: 服务对象
    """
    result, _entries = await _parse_upload(files, paths, service)
    return Response.success(data=PackageParseResponse(
        valid=result.valid, name=result.name, description=result.description,
        category=result.category, tags=result.tags, keywords=result.keywords,
        file_extensions=result.file_extensions, body=result.body, content=result.content,
        metadata=result.metadata, assets=[_asset_item(a) for a in result.assets],
        errors=result.errors, warnings=result.warnings,
    ))


@router.post(path="/package/save", response_model=Response[SkillItem], summary="保存已确认的技能包")
async def save_package(
        files: List[UploadFile] = File(...),
        paths: Optional[str] = Form(None),
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """保存技能包

    Args:
        files: 文件列表
        paths: 路径列表
        user: 用户对象
        service: 服务对象
    """
    result, entries = await _parse_upload(files, paths, service)
    if not result.valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=localized(
                "Skill package validation failed: {errors}",
                errors="; ".join(result.errors[:5]),
            ),
        )
    try:
        skill = await service.save_package(user.id, result, entries)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e)
    return Response.success(data=_to_item(skill, with_content=True), msg="技能包已保存(未执行其中脚本)")


# ── 详情/版本/资源/操作 ─────────────────────────────────

@router.get(path="/{skill_id}", response_model=Response[SkillItem], summary="技能详情")
async def get_skill(
        skill_id: str,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """获取技能

    Args:
        skill_id: 技能 ID
        user: 用户对象
        service: 服务对象
    """
    try:
        skill = await service.get_detail(user.id, skill_id, _is_admin(user))
        stats = await service.get_stats(user.id, skill_id, _is_admin(user))
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    state = None
    try:
        from app.bootstrap.wiring.resources import get_uow
        async with get_uow() as uow:
            state = await uow.skill_catalog.get_state(user.id, skill_id)
    except Exception:
        state = None
    return Response.success(data=_to_item(skill, stats, state, with_content=True))


@router.get(path="/{skill_id}/versions", response_model=Response[ListVersionResponse], summary="技能版本列表")
async def list_versions(
        skill_id: str,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """列出版本

    Args:
        skill_id: 技能 ID
        user: 用户对象
        service: 服务对象
    """
    try:
        versions = await service.list_versions(user.id, skill_id, _is_admin(user))
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return Response.success(data=ListVersionResponse(
        versions=[_version_item(v) for v in versions], total=len(versions),
    ))


@router.get(path="/{skill_id}/versions/{version_id}", response_model=Response[SkillVersionItem],
            summary="技能版本详情(含完整SKILL.md)")
async def get_version(
        skill_id: str,
        version_id: str,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """获取版本

    Args:
        skill_id: 技能 ID
        version_id: 版本 ID
        user: 用户对象
        service: 服务对象
    """
    try:
        version = await service.get_version(user.id, skill_id, version_id, _is_admin(user))
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return Response.success(data=_version_item(version, with_content=True))


@router.get(path="/{skill_id}/assets", response_model=Response[ListAssetResponse], summary="技能资源清单")
async def list_assets(
        skill_id: str,
        version_id: Optional[str] = None,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """列出资产

    Args:
        skill_id: 技能 ID
        version_id: 版本 ID
        user: 用户对象
        service: 服务对象
    """
    try:
        assets = await service.list_assets(user.id, skill_id, _is_admin(user), version_id)
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return Response.success(data=ListAssetResponse(
        assets=[_asset_item(a) for a in assets], total=len(assets),
    ))


@router.patch(path="/{skill_id}", response_model=Response[SkillItem], summary="编辑技能(新增版本)")
async def update_skill(
        skill_id: str,
        request: UpdateSkillRequest,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """更新技能

    Args:
        skill_id: 技能 ID
        request: 请求对象
        user: 用户对象
        service: 服务对象
    """
    try:
        skill = await service.update_personal(
            user.id, skill_id,
            description=request.description, content=request.content,
            category=request.category, keywords=request.keywords,
            file_extensions=request.file_extensions,
            change_note=request.change_note, is_admin=_is_admin(user),
        )
    except SkillAccessError as e:
        raise _access_error(e)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e)
    return Response.success(data=_to_item(skill, with_content=True), msg="已生成新版本")


@router.post(path="/{skill_id}/enable", response_model=Response[SkillItem], summary="启停技能")
async def set_skill_enabled(
        skill_id: str,
        request: EnableSkillRequest,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """设置技能启用状态

    Args:
        skill_id: 技能 ID
        request: 请求对象
        user: 用户对象
        service: 服务对象
    """
    try:
        skill = await service.set_enabled(user.id, skill_id, request.enabled, _is_admin(user))
    except SkillAccessError as e:
        raise _access_error(e)
    return Response.success(data=_to_item(skill), msg="已启用" if request.enabled else "已停用")


@router.delete(path="/{skill_id}", response_model=Response, summary="归档/删除技能(软删除)")
async def archive_skill(
        skill_id: str,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """归档技能

    Args:
        skill_id: 技能 ID
        user: 用户对象
        service: 服务对象
    """
    try:
        await service.archive(user.id, skill_id, _is_admin(user))
    except SkillAccessError as e:
        raise _access_error(e)
    return Response.success(data={"skill_id": skill_id, "archived": True}, msg="技能已归档")


@router.post(path="/{skill_id}/rollback/{version_id}", response_model=Response[RollbackResponse],
             summary="回滚到历史版本(新增版本)")
async def rollback_skill(
        skill_id: str,
        version_id: str,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """回滚技能

    Args:
        skill_id: 技能 ID
        version_id: 版本 ID
        user: 用户对象
        service: 服务对象
    """
    try:
        version = await service.rollback(user.id, skill_id, version_id, _is_admin(user))
    except SkillAccessError as e:
        raise _access_error(e)
    return Response.success(data=RollbackResponse(
        skill_id=skill_id, version_id=version.id, version_no=version.version_no,
    ), msg=f"已回滚并生成新版本 v{version.version_no}")


@router.post(path="/{skill_id}/submit-review", response_model=Response[SkillItem],
             summary="提交公开审核(个人技能转公开, 通过后才对他人可见)")
async def submit_skill_for_review(
        skill_id: str,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """提交个人技能公开审核

    Args:
        skill_id: 技能 ID
        user: 用户对象
        service: 服务对象
    """
    try:
        skill = await service.submit_for_review(user.id, skill_id)
    except SkillAccessError as e:
        raise _access_error(e)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e)
    return Response.success(data=_to_item(skill, with_content=True), msg="已提交审核，通过后其他人可见")


@router.post(path="/{skill_id}/install", response_model=Response[InstallSkillResponse], summary="安装技能")
async def install_skill(
        skill_id: str,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """安装技能

    Args:
        skill_id: 技能 ID
        user: 用户对象
        service: 服务对象
    """
    try:
        state = await service.set_installed(user.id, skill_id, True)
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e)
    return Response.success(data=InstallSkillResponse(
        skill_id=skill_id, installed=state.installed, enabled=state.enabled,
    ), msg="技能已安装")


@router.post(path="/{skill_id}/uninstall", response_model=Response[InstallSkillResponse], summary="卸载技能")
async def uninstall_skill(
        skill_id: str,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """卸载技能

    Args:
        skill_id: 技能 ID
        user: 用户对象
        service: 服务对象
    """
    try:
        state = await service.set_installed(user.id, skill_id, False)
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return Response.success(data=InstallSkillResponse(
        skill_id=skill_id, installed=state.installed, enabled=state.enabled,
    ), msg="技能已卸载")


@router.post(path="/{skill_id}/favorite", response_model=Response[FavoriteSkillResponse], summary="收藏技能")
async def favorite_skill(
        skill_id: str,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """收藏技能

    Args:
        skill_id: 技能 ID
        user: 用户对象
        service: 服务对象
    """
    try:
        state = await service.set_favorite(user.id, skill_id, True)
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return Response.success(data=FavoriteSkillResponse(skill_id=skill_id, favorite=state.favorite), msg="已收藏")


@router.post(path="/{skill_id}/unfavorite", response_model=Response[FavoriteSkillResponse], summary="取消收藏")
async def unfavorite_skill(
        skill_id: str,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """取消收藏技能

    Args:
        skill_id: 技能 ID
        user: 用户对象
        service: 服务对象
    """
    try:
        state = await service.set_favorite(user.id, skill_id, False)
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return Response.success(data=FavoriteSkillResponse(skill_id=skill_id, favorite=state.favorite), msg="已取消收藏")


@router.get(path="/{skill_id}/stats", response_model=Response[SkillStatsItem], summary="技能统计")
async def skill_stats(
        skill_id: str,
        user: User = Depends(get_current_user),
        service: SkillCatalogService = Depends(get_skill_catalog_service),
):
    """技能统计

    Args:
        skill_id: 技能 ID
        user: 用户对象
        service: 服务对象
    """
    try:
        stats = await service.get_stats(user.id, skill_id, _is_admin(user))
    except SkillAccessError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return Response.success(data=_stats_item(stats))