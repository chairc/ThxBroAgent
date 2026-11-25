#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""系统设置路由
- GET  /app-config/ui          公开只读(品牌/导航), 登录页与侧边栏使用
- GET  /admin/system-settings  仅超级管理员: 查看全部覆盖项与生效值
- PUT  /admin/system-settings  仅超级管理员: 修改品牌/LOGO/侧边栏显隐/配置覆盖项
"""
import logging

from fastapi import APIRouter, Depends

from app.application.admin.settings.service import SystemSettingsService
from app.domain.identity.models.user import User
from app.interfaces.schemas.base import Response
from app.interfaces.schemas.admin.system_settings import (
    SystemSettingsUpdateRequest,
    SystemSettingsView,
    UiSettingsResponse,
)
from app.bootstrap.wiring.config import get_system_settings_service
from app.interfaces.http.dependencies import require_super_admin

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/app-config", tags=["设置模块"])
admin_router = APIRouter(prefix="/admin", tags=["系统管理"])


@router.get(
    path="/ui",
    response_model=Response[UiSettingsResponse],
    summary="获取前端运行时设置",
    description="免鉴权返回平台名称/LOGO/侧边栏显隐, 供登录页与主界面渲染",
)
async def get_ui_settings(
        service: SystemSettingsService = Depends(get_system_settings_service),
) -> Response[UiSettingsResponse]:
    """读取前端 UI 设置

    Args:
        service: 应用服务（依赖注入）
    """
    data = await service.get_public_settings()
    return Response.success(msg="获取前端设置成功", data=UiSettingsResponse.model_validate(data))


@admin_router.get(
    path="/system-settings",
    response_model=Response[SystemSettingsView],
    summary="获取系统设置(超级管理员)",
    description="返回数据库中的全部覆盖项及当前生效值, 仅超级管理员可查看",
)
async def get_system_settings(
        service: SystemSettingsService = Depends(get_system_settings_service),
        _current_user: User = Depends(require_super_admin),
) -> Response[SystemSettingsView]:
    """读取系统设置

    Args:
        service: 应用服务（依赖注入）
        _current_user: 当前登录用户（依赖注入）
    """
    data = await service.get_admin_settings()
    return Response.success(msg="获取系统设置成功", data=SystemSettingsView.model_validate(data))


@admin_router.put(
    path="/system-settings",
    response_model=Response[SystemSettingsView],
    summary="更新系统设置(超级管理员)",
    description=(
        "修改平台名称/LOGO/侧边栏显隐, 或按点分路径覆盖 config.yaml 配置项; "
        "空值表示删除覆盖项, 回退到 config.yaml/代码默认值"
    ),
)
async def update_system_settings(
        request: SystemSettingsUpdateRequest,
        service: SystemSettingsService = Depends(get_system_settings_service),
        current_user: User = Depends(require_super_admin),
) -> Response[SystemSettingsView]:
    """更新系统设置

    Args:
        request: 请求体
        service: 应用服务（依赖注入）
        current_user: 当前登录用户（依赖注入）
    """
    data = await service.update_settings(request.values, updated_by=current_user.id)
    return Response.success(msg="系统设置已保存", data=SystemSettingsView.model_validate(data))
