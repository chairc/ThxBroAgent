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

"""管理端资料库配额路由。

路由前缀: /admin/drive, tags=["系统管理-资料库配额"]
鉴权: 路由策略 admin.drive.read / admin.drive.write（平台管理员按码访问，超管直通）；
`LIBRARY_ENABLED=off` 时按不存在处理(404)。
"""
import logging

from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.application.admin.models import PaginationMeta
from app.application.admin.settings.service import SystemSettingsService
from app.application.drive.service import DriveService
from app.bootstrap.wiring.config import get_system_settings_service
from app.bootstrap.wiring.drive import get_drive_service
from app.core.features import is_library_enabled
from app.core.i18n import localized
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import get_current_user
from app.interfaces.schemas import Response
from app.interfaces.schemas.admin.drive_quota import (
    AdminDriveDefaultQuotaResponse,
    AdminDriveDefaultQuotaUpdateRequest,
    AdminDriveQuotaUpdateRequest,
    AdminDriveQuotaUpdateResponse,
    AdminDriveRecomputeResponse,
    AdminDriveUserQuotaItem,
    AdminDriveUserQuotaListResponse,
)

logger = logging.getLogger(__name__)

# 全局默认配额复用系统设置覆盖键，只允许经由本路由读写该单个键
_DEFAULT_QUOTA_KEY = "library_config.default_quota_bytes"


def _extract_default_quota(overrides: dict) -> int | None:
    """从系统设置覆盖项中提取默认配额

    Args:
        overrides: 系统设置覆盖项

    Returns:
        默认配额字节数；未配置或值非法时返回 None
    """
    value = overrides.get(_DEFAULT_QUOTA_KEY)
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def require_drive_admin_enabled() -> None:
    """功能开关守卫：关闭时按不存在处理"""
    if not is_library_enabled():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=localized("The drive feature is not enabled"),
        )


router = APIRouter(
    prefix="/admin/drive",
    tags=["系统管理-资料库配额"],
    dependencies=[Depends(require_drive_admin_enabled)],
)


@router.get(
    path="/default-quota",
    response_model=Response[AdminDriveDefaultQuotaResponse],
    summary="查看全局默认云空间配额",
)
async def get_default_quota(
        settings_service: SystemSettingsService = Depends(get_system_settings_service),
) -> Response[AdminDriveDefaultQuotaResponse]:
    """查看全局默认配额

    Args:
        settings_service: 系统设置服务
    """
    view = await settings_service.get_admin_settings()
    return Response.success(
        data=AdminDriveDefaultQuotaResponse(
            quota_bytes=_extract_default_quota(view["overrides"]),
        )
    )


@router.put(
    path="/default-quota",
    response_model=Response[AdminDriveDefaultQuotaResponse],
    summary="设置全局默认云空间配额",
)
async def update_default_quota(
        request: AdminDriveDefaultQuotaUpdateRequest,
        current_user: User = Depends(get_current_user),
        settings_service: SystemSettingsService = Depends(get_system_settings_service),
) -> Response[AdminDriveDefaultQuotaResponse]:
    """设置全局默认配额

    Args:
        request: 请求对象(空值清除覆盖)
        current_user: 当前用户
        settings_service: 系统设置服务
    """
    updated = await settings_service.update_settings(
        {_DEFAULT_QUOTA_KEY: request.quota_bytes},
        updated_by=current_user.id,
    )
    return Response.success(
        msg="默认配额已更新",
        data=AdminDriveDefaultQuotaResponse(
            quota_bytes=_extract_default_quota(updated["overrides"]),
        ),
    )


@router.get(
    path="/users",
    response_model=Response[AdminDriveUserQuotaListResponse],
    summary="用户云空间用量与配额列表",
)
async def list_user_quotas(
        query: str = Query(default="", max_length=100, description="用户名/手机号/邮箱"),
        limit: int = Query(default=100, ge=1, le=500, description="返回条数上限(兼容)"),
        page: Annotated[Optional[int], Query(ge=1, description="页码(从1开始,不传则返回limit内全量)")] = None,
        page_size: Annotated[Optional[int], Query(ge=1, le=100, description="每页数量(1-100)")] = None,
        service: DriveService = Depends(get_drive_service),
) -> Response[AdminDriveUserQuotaListResponse]:
    """列出用户配额

    Args:
        query: 搜索关键词
        limit: 返回上限(兼容旧调用)
        page: 页码(不传则按 limit 返回)
        page_size: 每页数量
        service: 文件库服务
    """
    pagination = None
    if page is not None or page_size is not None:
        current_page = page or 1
        size = page_size or 20
        rows, total = await service.list_user_quotas_page(query, current_page, size)
        pagination = PaginationMeta(
            page=current_page,
            page_size=size,
            total=total,
            total_pages=max(1, (total + size - 1) // size),
        )
    else:
        rows = await service.list_user_quotas(query, limit)
    return Response.success(
        data=AdminDriveUserQuotaListResponse(
            users=[AdminDriveUserQuotaItem(**row) for row in rows],
            pagination=pagination,
        )
    )


@router.put(
    path="/users/{user_id}/quota",
    response_model=Response[AdminDriveQuotaUpdateResponse],
    summary="设置单用户云空间配额",
)
async def update_user_quota(
        user_id: str,
        request: AdminDriveQuotaUpdateRequest,
        current_user: User = Depends(get_current_user),
        service: DriveService = Depends(get_drive_service),
) -> Response[AdminDriveQuotaUpdateResponse]:
    """设置单用户配额

    Args:
        user_id: 目标用户 ID
        request: 请求对象
        current_user: 当前用户
        service: 文件库服务
    """
    quota = await service.set_user_quota(user_id, request.quota_bytes, current_user.id)
    return Response.success(
        msg="配额已更新",
        data=AdminDriveQuotaUpdateResponse(
            user_id=quota.user_id,
            quota_bytes=quota.quota_bytes,
        ),
    )


@router.post(
    path="/users/{user_id}/recompute",
    response_model=Response[AdminDriveRecomputeResponse],
    summary="重算单用户云空间用量",
)
async def recompute_user_usage(
        user_id: str,
        service: DriveService = Depends(get_drive_service),
) -> Response[AdminDriveRecomputeResponse]:
    """重算用户用量

    Args:
        user_id: 目标用户 ID
        service: 文件库服务
    """
    usage = await service.recompute_usage(user_id)
    return Response.success(
        msg="用量已重算",
        data=AdminDriveRecomputeResponse(
            user_id=usage.user_id,
            used_bytes=usage.used_bytes,
        ),
    )
