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

"""HTTP 请求级依赖：当前登录用户与功能开关。

只依赖 application/domain 的用例与模型，不承担对象装配（装配在 app.bootstrap.wiring）。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。

管理端授权统一由 `authz/enforcer.py` 的路由策略判定，本模块不再提供身份守卫。
"""
import logging

from fastapi import Depends, HTTPException, Request, status

from app.core.i18n import resolve_request_locale
from app.core.features import (
    is_credits_admin_enabled,
    is_credits_recharge_enabled,
    is_credits_user_subscription_enabled,
    is_subscription_plan_enabled,
)
from app.core.security import get_current_user_id
from app.domain.identity.models.user import User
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


def require_subscription_plan_enabled() -> None:
    """订阅计划开关守卫：关闭时接口按不存在处理

    Raises:
        HTTPException: 开关关闭时返回 404
    """
    if not is_subscription_plan_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


def require_credits_user_subscription_enabled() -> None:
    """用户端套餐积分开关守卫：关闭时接口按不存在处理"""
    if not is_credits_user_subscription_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


def require_credits_recharge_enabled_optional() -> None:
    """充值/升级接口守卫：关闭时路由按不存在处理"""
    if not is_credits_recharge_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


def require_credits_admin_enabled() -> None:
    """管理端套餐积分配置守卫：关闭时路由按不存在处理"""
    if not is_credits_admin_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")