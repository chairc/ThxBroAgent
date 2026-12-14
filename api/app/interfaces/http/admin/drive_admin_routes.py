#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""管理端资料库配额路由。

路由前缀: /admin/drive, tags=["系统管理-资料库配额"]
鉴权: 超级管理员；`LIBRARY_ENABLED=off` 时按不存在处理(404)。
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.application.drive.service import DriveService
from app.bootstrap.wiring.drive import get_drive_service
from app.core.features import is_library_enabled
from app.core.i18n import localized
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import require_super_admin
from app.interfaces.schemas import Response
from app.interfaces.schemas.admin.drive_quota import (
    AdminDriveQuotaUpdateRequest,
    AdminDriveQuotaUpdateResponse,
    AdminDriveRecomputeResponse,
    AdminDriveUserQuotaItem,
    AdminDriveUserQuotaListResponse,
)

logger = logging.getLogger(__name__)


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
    path="/users",
    response_model=Response[AdminDriveUserQuotaListResponse],
    summary="用户云空间用量与配额列表",
)
async def list_user_quotas(
        query: str = Query(default="", max_length=100, description="用户名/手机号/邮箱"),
        limit: int = Query(default=100, ge=1, le=500, description="返回条数上限"),
        _admin: User = Depends(require_super_admin),
        service: DriveService = Depends(get_drive_service),
) -> Response[AdminDriveUserQuotaListResponse]:
    """列出用户配额

    Args:
        query: 搜索关键词
        limit: 返回上限
        _admin: 当前超级管理员
        service: 文件库服务
    """
    rows = await service.list_user_quotas(query, limit)
    return Response.success(
        data=AdminDriveUserQuotaListResponse(
            users=[AdminDriveUserQuotaItem(**row) for row in rows]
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
        current_admin: User = Depends(require_super_admin),
        service: DriveService = Depends(get_drive_service),
) -> Response[AdminDriveQuotaUpdateResponse]:
    """设置单用户配额

    Args:
        user_id: 目标用户 ID
        request: 请求对象
        current_admin: 当前超级管理员
        service: 文件库服务
    """
    quota = await service.set_user_quota(user_id, request.quota_bytes, current_admin.id)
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
        _admin: User = Depends(require_super_admin),
        service: DriveService = Depends(get_drive_service),
) -> Response[AdminDriveRecomputeResponse]:
    """重算用户用量

    Args:
        user_id: 目标用户 ID
        _admin: 当前超级管理员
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
