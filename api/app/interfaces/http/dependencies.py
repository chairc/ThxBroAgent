#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""HTTP 请求级依赖：当前登录用户与角色校验。

只依赖 application/domain 的用例与模型，不承担对象装配（装配在 app.bootstrap.wiring）。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging

from fastapi import Depends, HTTPException, Request, status

from app.core.i18n import resolve_request_locale
from app.core.features import is_subscription_plan_enabled
from app.core.security import get_current_user_id
from app.domain.identity.models.user import User, UserRole
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)


async def get_request_locale(request: Request) -> str:
    """解析本次请求应使用的语言

    用于不经过统一异常出口的响应（如直接返回 `Response.fail`）。

    Args:
        request: 请求对象

    Returns:
        受支持语言，开关关闭时恒为 legacy 中文
    """
    return resolve_request_locale(
        request.headers.get("X-Locale"),
        request.headers.get("Accept-Language"),
    )


async def get_current_user(
        request: Request,
        user_id: str = Depends(get_current_user_id),
) -> User:
    """获取当前登录的完整User对象(含角色信息)

    优先复用 `AuthMiddleware` 已加载的领域用户，避免同一请求重复查库；
    未命中缓存时通过 UoW 从 DB 加载。注销冻结或认证版本不一致同样拒绝。

    Args:
        request: 当前请求(复用中间件写入的用户与认证版本)
        user_id: 用户 ID
    """
    cached = getattr(request.state, "user", None)
    if isinstance(cached, User) and cached.id == user_id:
        user = cached
    else:
        async with get_uow() as uow:
            user = await uow.user.get_by_id(user_id)
        request.state.user = user
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token_version = getattr(request.state, "auth_version", None)
    if token_version is not None and int(token_version) != user.auth_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The token is no longer valid, please sign in again",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


async def require_admin(
        current_user: User = Depends(get_current_user),
) -> User:
    """要求当前用户为平台管理员或超管(可访问系统管理功能)

    平台管理员(role=admin)管理全平台数据，可写范围由权限码决定。

    Args:
        current_user: 当前用户
    """
    if current_user.role not in (UserRole.SUPER_ADMIN, UserRole.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permission, administrator rights are required",
        )
    return current_user


async def require_super_admin(
        current_user: User = Depends(get_current_user),
) -> User:
    """要求当前用户为超管(可修改系统MCP/A2A配置)

    Args:
        current_user: 当前用户
    """
    if current_user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permission, super administrator rights are required",
        )
    return current_user


def require_subscription_plan_enabled() -> None:
    """订阅计划开关守卫：关闭时接口按不存在处理

    Raises:
        HTTPException: 开关关闭时返回 404
    """
    if not is_subscription_plan_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")