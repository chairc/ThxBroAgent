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

"""文件库路由。

路由前缀: /drive, tags=["资料库-文件库"]
鉴权: 全部端点 Depends(get_current_user_id), 服务层带归属与权限校验。
开关: `LIBRARY_ENABLED=off` 时全部端点按不存在处理(404)。
"""
import logging
import mimetypes
import urllib.parse
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from starlette.responses import StreamingResponse

from app.application.drive.service import DriveService
from app.bootstrap.wiring.drive import get_drive_service
from app.core.features import is_library_enabled, is_library_share_link_enabled
from app.core.i18n import localized
from app.core.security import get_current_user_id
from app.interfaces.schemas import Response, as_utc
from app.interfaces.schemas.drive.drive import (
    DriveAgentGrantRequest,
    DriveAttachmentItem,
    DriveContentResponse,
    DriveContentSaveRequest,
    DriveEntryItem,
    DriveEntryUpdateRequest,
    DriveFavoriteRequest,
    DriveFolderCreateRequest,
    DriveFolderCreateResponse,
    DrivePublicMetaResponse,
    DriveSearchResponse,
    DriveShareCreateRequest,
    DriveShareItem,
    DriveShareLinkCreateRequest,
    DriveShareLinkItem,
    DriveTextFileCreateRequest,
    DriveUsageResponse,
    ListDriveEntriesResponse,
    ListDriveShareLinksResponse,
    ListDriveSharesResponse,
)

logger = logging.getLogger(__name__)


def require_library_enabled() -> None:
    """功能开关守卫：关闭时按不存在处理，避免暴露半成品接口"""
    if not is_library_enabled():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=localized("The drive feature is not enabled"),
        )


router = APIRouter(
    prefix="/drive",
    tags=["资料库-文件库"],
    dependencies=[Depends(require_library_enabled)],
)


def _to_entry_item(entry) -> DriveEntryItem:
    """节点领域模型→Schema(时间字段统一补 UTC 标识)"""
    return DriveEntryItem(
        entry_id=entry.id,
        parent_id=entry.parent_id,
        entry_type=entry.entry_type,
        name=entry.name,
        extension=entry.extension,
        mime_type=entry.mime_type,
        size_bytes=entry.size_bytes,
        content_kind=entry.content_kind,
        index_status=entry.index_status,
        created_at=as_utc(entry.created_at),
        updated_at=as_utc(entry.updated_at),
    )


def _to_share_item(share) -> DriveShareItem:
    """站内共享领域模型→Schema"""
    return DriveShareItem(
        share_id=share.id,
        entry_id=share.entry_id,
        grantee_user_id=share.grantee_user_id,
        permission=share.permission,
        created_by=share.created_by,
        created_at=as_utc(share.created_at),
    )


def _to_share_link_item(link) -> DriveShareLinkItem:
    """外链领域模型→Schema(不返回密码哈希)"""
    return DriveShareLinkItem(
        link_id=link.id,
        entry_id=link.entry_id,
        token=link.token,
        permission=link.permission,
        expires_at=as_utc(link.expires_at),
        has_password=bool(link.password_hash),
        revoked_at=as_utc(link.revoked_at),
        created_at=as_utc(link.created_at),
    )


def _client_ip(request: Request) -> str:
    """读取客户端 IP(优先反代头部)"""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def require_share_link_enabled() -> None:
    """外链开关守卫：关闭时按不存在处理"""
    if not is_library_share_link_enabled():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=localized("The share link feature is not enabled"),
        )


@router.get(
    path="/entries",
    response_model=Response[ListDriveEntriesResponse],
    summary="文件库列表",
    description="列出当前用户指定目录下的文件夹与文件；parent_id 为空表示根目录。",
)
async def list_entries(
        parent_id: Optional[str] = Query(default=None, description="父目录 ID(空=根目录)"),
        entry_filter: Literal["all", "favorite", "shared"] = Query(
            default="all", alias="filter", description="筛选: all/favorite/shared",
        ),
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[ListDriveEntriesResponse]:
    """列出文件库节点

    Args:
        parent_id: 父目录 ID
        entry_filter: 筛选范围
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    entries = await service.list_entries(current_user_id, parent_id, entry_filter)
    return Response.success(
        data=ListDriveEntriesResponse(
            entries=[_to_entry_item(entry) for entry in entries],
            total=len(entries),
        )
    )


@router.get(
    path="/entries/{entry_id}",
    response_model=Response[DriveEntryItem],
    summary="文件库节点详情",
)
async def get_entry(
        entry_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[DriveEntryItem]:
    """读取节点详情

    Args:
        entry_id: 节点 ID
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    entry = await service.get_entry(current_user_id, entry_id)
    return Response.success(data=_to_entry_item(entry))


@router.post(
    path="/folders",
    response_model=Response[DriveFolderCreateResponse],
    summary="新建文件夹",
)
async def create_folder(
        request: DriveFolderCreateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[DriveFolderCreateResponse]:
    """新建文件夹

    Args:
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    folder = await service.create_folder(
        user_id=current_user_id,
        name=request.name,
        parent_id=request.parent_id,
    )
    return Response.success(
        msg="创建文件夹成功",
        data=DriveFolderCreateResponse(entry_id=folder.id),
    )


@router.post(
    path="/entries/{entry_id}/update",
    response_model=Response[DriveEntryItem],
    summary="重命名/移动节点",
    description="显式传 parent_id 才移动；parent_id 为 null 表示移到根目录。",
)
async def update_entry(
        entry_id: str,
        request: DriveEntryUpdateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[DriveEntryItem]:
    """重命名或移动节点

    Args:
        entry_id: 节点 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    entry = await service.update_entry(
        user_id=current_user_id,
        entry_id=entry_id,
        name=request.name,
        parent_id=request.parent_id,
        move_parent="parent_id" in request.model_fields_set,
    )
    return Response.success(msg="更新成功", data=_to_entry_item(entry))


@router.post(
    path="/files/upload",
    response_model=Response[DriveEntryItem],
    summary="上传文件到文件库",
    description="复用对象存储写入 files 表，再登记文件库节点；PDF/Office 与文本文件同步建立全文索引。",
)
async def upload_file(
        file: UploadFile = File(..., description="上传文件"),
        parent_id: Optional[str] = Form(default=None, description="父目录 ID(空=根目录)"),
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[DriveEntryItem]:
    """上传文件

    Args:
        file: 上传文件
        parent_id: 父目录 ID
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    entry = await service.upload_file(
        user_id=current_user_id,
        upload_file=file,
        parent_id=parent_id,
    )
    return Response.success(msg="上传成功", data=_to_entry_item(entry))


@router.get(
    path="/entries/{entry_id}/download-url",
    response_model=Response[dict],
    summary="文件预签名直链",
    description="不可直连时返回 422，前端应回退 /download 代理下载。",
)
async def get_download_url(
        entry_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[dict]:
    """获取文件预签名直链

    Args:
        entry_id: 节点 ID
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    url = await service.get_download_url(current_user_id, entry_id)
    return Response.success(msg="获取文件直链成功", data={"url": url})


@router.get(
    path="/entries/{entry_id}/download",
    summary="文件代理下载",
    description="从对象存储读取文件流；预签名不可用时由前端回退到此接口。",
)
async def download_entry(
        entry_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> StreamingResponse:
    """下载文件

    Args:
        entry_id: 节点 ID
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    file_data, file_info = await service.download_file(current_user_id, entry_id)
    encoded_filename = urllib.parse.quote(file_info.filename)
    media_type = file_info.mime_type or (
        mimetypes.guess_type(file_info.filename or "")[0] or "application/octet-stream"
    )
    return StreamingResponse(
        content=file_data,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename*=utf-8''{encoded_filename}",
            "Content-Length": str(file_info.size),
        },
    )


@router.post(
    path="/files",
    response_model=Response[DriveEntryItem],
    summary="新建文本文件",
    description="支持 Markdown/HTML/TXT；未写扩展名时按格式自动补全。",
)
async def create_text_file(
        request: DriveTextFileCreateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[DriveEntryItem]:
    """新建文本文件

    Args:
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    entry = await service.create_text_file(
        user_id=current_user_id,
        name=request.name,
        file_format=request.format,
        parent_id=request.parent_id,
        content=request.content,
    )
    return Response.success(msg="创建成功", data=_to_entry_item(entry))


@router.get(
    path="/entries/{entry_id}/content",
    response_model=Response[DriveContentResponse],
    summary="读取文本正文",
)
async def get_text_content(
        entry_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[DriveContentResponse]:
    """读取文本正文

    Args:
        entry_id: 节点 ID
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    entry, content = await service.get_text_content(current_user_id, entry_id)
    return Response.success(
        data=DriveContentResponse(
            entry_id=content.entry_id,
            text_content=content.text_content,
            char_count=content.char_count,
            # 乐观锁基准取节点版本时间: 保存接口比较的是 entry.updated_at,
            # 正文行 updated_at 由正文写入时间决定, 与节点版本不同源
            updated_at=as_utc(entry.updated_at),
        )
    )


@router.post(
    path="/entries/{entry_id}/save",
    response_model=Response[DriveEntryItem],
    summary="保存文本正文",
    description="带 base_updated_at 乐观锁；版本不一致返回 409。",
)
async def save_text_content(
        entry_id: str,
        request: DriveContentSaveRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[DriveEntryItem]:
    """保存文本正文

    Args:
        entry_id: 节点 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    entry = await service.save_text_content(
        user_id=current_user_id,
        entry_id=entry_id,
        content=request.content,
        base_updated_at=request.base_updated_at,
    )
    return Response.success(msg="保存成功", data=_to_entry_item(entry))


@router.post(
    path="/entries/{entry_id}/attachment",
    response_model=Response[DriveAttachmentItem],
    summary="生成加入对话的文件快照",
    description="二进制文件返回既有 file；文本文件按当前正文生成/复用快照。",
)
async def create_attachment(
        entry_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[DriveAttachmentItem]:
    """生成加入对话的文件快照

    Args:
        entry_id: 节点 ID
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    file_info = await service.ensure_attachment(current_user_id, entry_id)
    return Response.success(
        msg="生成附件成功",
        data=DriveAttachmentItem(
            file_id=file_info.id,
            filename=file_info.filename,
            extension=file_info.extension,
            mime_type=file_info.mime_type,
            size=file_info.size,
        ),
    )


@router.get(
    path="/search",
    response_model=Response[DriveSearchResponse],
    summary="检索文件库",
    description="在当前用户可见范围内检索名称与正文；结果按相关度与更新时间排序。",
)
async def search_entries(
        q: str = Query(..., min_length=1, max_length=200, description="检索词"),
        limit: int = Query(default=50, ge=1, le=100, description="返回条数上限"),
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[DriveSearchResponse]:
    """检索文件库

    Args:
        q: 检索词
        limit: 返回上限
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    entries = await service.search_entries(current_user_id, q, limit)
    return Response.success(
        data=DriveSearchResponse(
            entries=[_to_entry_item(entry) for entry in entries],
            total=len(entries),
        )
    )


@router.post(
    path="/entries/{entry_id}/agent-grant",
    response_model=Response,
    summary="授权 Agent 协同写入",
    description="用户在界面显式授权后，Agent 才能在本会话内修改该文件。",
)
async def grant_agent_write(
        entry_id: str,
        request: DriveAgentGrantRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response:
    """授权 Agent 协同写入

    Args:
        entry_id: 节点 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    await service.grant_agent_write(current_user_id, entry_id, request.session_id)
    return Response.success(msg="授权成功")


@router.post(
    path="/entries/{entry_id}/favorite",
    response_model=Response,
    summary="收藏/取消收藏",
)
async def set_favorite(
        entry_id: str,
        request: DriveFavoriteRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response:
    """收藏或取消收藏

    Args:
        entry_id: 节点 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    await service.set_favorite(current_user_id, entry_id, request.favorite)
    return Response.success(msg="更新收藏状态成功")


@router.get(
    path="/entries/{entry_id}/shares",
    response_model=Response[ListDriveSharesResponse],
    summary="站内共享列表",
)
async def list_shares(
        entry_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[ListDriveSharesResponse]:
    """列出站内共享

    Args:
        entry_id: 节点 ID
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    shares = await service.list_shares(current_user_id, entry_id)
    return Response.success(
        data=ListDriveSharesResponse(shares=[_to_share_item(share) for share in shares])
    )


@router.post(
    path="/entries/{entry_id}/shares",
    response_model=Response[DriveShareItem],
    summary="新增站内共享",
)
async def add_share(
        entry_id: str,
        request: DriveShareCreateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[DriveShareItem]:
    """新增站内共享

    Args:
        entry_id: 节点 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    share = await service.add_share(
        user_id=current_user_id,
        entry_id=entry_id,
        grantee_user_id=request.grantee_user_id,
        permission=request.permission,
    )
    return Response.success(msg="共享成功", data=_to_share_item(share))


@router.post(
    path="/entries/{entry_id}/shares/{grantee_user_id}/delete",
    response_model=Response,
    summary="移除站内共享",
)
async def remove_share(
        entry_id: str,
        grantee_user_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response:
    """移除站内共享

    Args:
        entry_id: 节点 ID
        grantee_user_id: 被授权用户
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    await service.remove_share(current_user_id, entry_id, grantee_user_id)
    return Response.success(msg="已移除共享")


@router.get(
    path="/entries/{entry_id}/share-links",
    response_model=Response[ListDriveShareLinksResponse],
    summary="外链列表",
    dependencies=[Depends(require_share_link_enabled)],
)
async def list_share_links(
        entry_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[ListDriveShareLinksResponse]:
    """列出外链

    Args:
        entry_id: 节点 ID
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    links = await service.list_share_links(current_user_id, entry_id)
    return Response.success(
        data=ListDriveShareLinksResponse(
            links=[_to_share_link_item(link) for link in links]
        )
    )


@router.post(
    path="/entries/{entry_id}/share-links",
    response_model=Response[DriveShareLinkItem],
    summary="创建外链",
    dependencies=[Depends(require_share_link_enabled)],
)
async def create_share_link(
        entry_id: str,
        request: DriveShareLinkCreateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[DriveShareLinkItem]:
    """创建外链

    Args:
        entry_id: 节点 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    link = await service.create_share_link(
        user_id=current_user_id,
        entry_id=entry_id,
        expires_at=request.expires_at,
        password=request.password,
    )
    return Response.success(msg="创建外链成功", data=_to_share_link_item(link))


@router.post(
    path="/share-links/{link_id}/revoke",
    response_model=Response,
    summary="撤销外链",
    dependencies=[Depends(require_share_link_enabled)],
)
async def revoke_share_link(
        link_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response:
    """撤销外链

    Args:
        link_id: 外链 ID
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    await service.revoke_share_link(current_user_id, link_id)
    return Response.success(msg="已撤销外链")


@router.post(
    path="/entries/{entry_id}/delete",
    response_model=Response,
    summary="删除节点",
    description="删除文件夹将级联删除其全部子节点。",
)
async def delete_entry(
        entry_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response:
    """删除节点

    Args:
        entry_id: 节点 ID
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    await service.delete_entry(current_user_id, entry_id)
    return Response.success(msg="删除成功")


@router.get(
    path="/usage",
    response_model=Response[DriveUsageResponse],
    summary="云空间用量",
)
async def get_usage(
        current_user_id: str = Depends(get_current_user_id),
        service: DriveService = Depends(get_drive_service),
) -> Response[DriveUsageResponse]:
    """读取云空间用量

    Args:
        current_user_id: 当前用户 ID
        service: 文件库服务
    """
    usage, quota_bytes, file_count = await service.get_usage(current_user_id)
    return Response.success(
        data=DriveUsageResponse(
            used_bytes=usage.used_bytes,
            quota_bytes=quota_bytes,
            file_count=file_count,
        )
    )


# ==================== 公开外链(无需登录, 令牌即凭证) ====================

public_router = APIRouter(
    prefix="/drive/public",
    tags=["资料库-外链"],
    dependencies=[
        Depends(require_library_enabled),
        Depends(require_share_link_enabled),
    ],
)


@public_router.get(
    path="/{token}",
    response_model=Response[DrivePublicMetaResponse],
    summary="外链元信息",
    description="仅返回文件名、大小与类型；不返回归属、父目录或内部路径。",
)
async def get_public_meta(
        token: str,
        request: Request,
        password: Optional[str] = Query(default=None, description="访问密码"),
        service: DriveService = Depends(get_drive_service),
) -> Response[DrivePublicMetaResponse]:
    """读取外链元信息

    Args:
        token: 外链令牌
        request: 请求对象(取客户端 IP)
        password: 访问密码
        service: 文件库服务
    """
    link, entry = await service.resolve_public_link(
        token, password or "", _client_ip(request),
    )
    return Response.success(
        data=DrivePublicMetaResponse(
            name=entry.name,
            extension=entry.extension,
            mime_type=entry.mime_type,
            size_bytes=entry.size_bytes,
            updated_at=as_utc(entry.updated_at),
            has_password=bool(link.password_hash),
        )
    )


@public_router.get(
    path="/{token}/download",
    summary="外链下载",
    description="校验有效期与密码后返回文件流；公开访问按令牌+IP限流。",
)
async def download_public(
        token: str,
        request: Request,
        password: Optional[str] = Query(default=None, description="访问密码"),
        service: DriveService = Depends(get_drive_service),
) -> StreamingResponse:
    """通过外链下载文件

    Args:
        token: 外链令牌
        request: 请求对象(取客户端 IP)
        password: 访问密码
        service: 文件库服务
    """
    file_data, file_info = await service.download_public(
        token, password or "", _client_ip(request),
    )
    encoded_filename = urllib.parse.quote(file_info.filename)
    media_type = file_info.mime_type or (
        mimetypes.guess_type(file_info.filename or "")[0] or "application/octet-stream"
    )
    return StreamingResponse(
        content=file_data,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename*=utf-8''{encoded_filename}",
            "Content-Length": str(file_info.size),
        },
    )
