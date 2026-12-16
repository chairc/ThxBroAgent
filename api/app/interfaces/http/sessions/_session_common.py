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

"""会话路由共享模块(路由拆分)

提供所有 /sessions 子路由共享的:
- _validate_session_ownership: 会话归属校验公共函数
- SSE推送/心跳间隔常量

避免在5个路由文件中重复定义,保证策略唯一来源。
"""
from typing import Optional

from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.application.sessions.lifecycle.service import SessionService
from app.domain.identity.models.user import UserRole
from app.core.config import get_settings

# SSE心跳保活间隔(秒)
SSE_HEARTBEAT_INTERVAL = 15


def session_stream_fallback_interval() -> int:
    """SSE会话列表正常路径周期兜底间隔(秒)

    主路径为Redis Pub/Sub事件驱动推送(毫秒级),此间隔仅作兜底轮询补偿:
    - Pub/Sub消息丢失/延迟时,确保最终一致(最大延迟=此间隔)
    - T1.4配置化: 5s→30s,配合多路复用+缓存命中降低无谓DB查询QPS
      (事件驱动为主时,周期兜底仅是安全网,无需高频)
    """
    return get_settings().session_stream_fallback_interval_seconds


def session_stream_polling_interval() -> int:
    """SSE会话列表纯轮询降级间隔(秒)

    Pub/Sub整体异常降级为纯轮询时的间隔: 保持5s短间隔,
    避免用户创建会话后长时间不可见(历史教训: 30s在纯轮询下延迟过大)。
    """
    return get_settings().session_stream_polling_interval_seconds


async def _validate_session_ownership(
        session_service: SessionService, session_id: str, user_id: str,
        allow_cross_user_read: bool = False,
) -> None:
    """校验会话是否属于当前用户, 不属于则抛出403

    Args:
        session_service: 会话服务
        session_id: 待校验的会话ID
        user_id: 当前登录用户ID
        allow_cross_user_read: 超管与平台管理员跨用户只读放行(详情/事件回放/文件等读接口);
            超管可读取任意会话, 平台管理员仅可读取非超管属主的会话;
            写操作(聊天/停止/删除等)必须保持归属校验,防止误触他人任务

    Raises:
        NotFoundError: 会话不存在
        BadRequestError: 会话不属于当前用户(无权访问)
    """
    session = await session_service.get_session(session_id)
    if not session:
        raise NotFoundError("The session does not exist, please verify and try again")
    if session.user_id and session.user_id != user_id:
        if allow_cross_user_read:
            actor_role = await _get_user_role(user_id)
            if actor_role == UserRole.SUPER_ADMIN:
                return
            if actor_role == UserRole.ADMIN:
                owner_role = await _get_user_role(session.user_id)
                if owner_role in (UserRole.ADMIN, UserRole.USER):
                    return
        raise BadRequestError("You cannot access this session")


async def _get_user_role(user_id: str) -> Optional[UserRole]:
    """查询用户角色(DB不可用时返回None, 调用方按无权限处理)"""
    try:
        from app.infrastructure.storage.postgres import get_uow
        async with get_uow() as uow:
            user = await uow.user.get_by_id(user_id)
        return user.role if user else None
    except Exception:
        return None
