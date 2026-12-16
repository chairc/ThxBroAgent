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

"""授权审计应用服务。

写入与业务变更同事务：`AUTHZ_AUDIT_REQUIRED=on` 时审计失败向上抛出，
由调用方 UoW 回滚业务写入；关闭时用 savepoint 隔离，失败只记结构化日志。
"""
import logging
from datetime import datetime
from typing import Callable, List, Optional, Tuple

from app.application.admin.base import require_organization_access
from app.core.features import is_authz_audit_required
from app.domain.identity.models.authz_audit import (
    SCOPE_ORGANIZATION,
    SCOPE_PLATFORM,
    AuthzAuditEvent,
)
from app.domain.identity.models.user import User
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger("app.application.identity.authz_audit")


def _actor_fields(operator: Optional[User]) -> Tuple[str, str]:
    """取操作者审计字段

    Args:
        operator: 操作者；内部调用可为空

    Returns:
        (actor_user_id, actor_role)
    """
    if operator is None:
        return "system", "system"
    return operator.id, operator.role.value


async def record_authz_event(
        uow: IUnitOfWork,
        *,
        action: str,
        target_type: str,
        operator: Optional[User],
        org_id: Optional[str] = None,
        target_id: Optional[str] = None,
        target_user_id: Optional[str] = None,
        detail: Optional[dict] = None,
) -> None:
    """追加一条授权审计事件

    Args:
        uow: 当前业务事务的 UoW
        action: 动作标识
        target_type: 目标类型
        operator: 操作者
        org_id: 组织作用域 ID
        target_id: 目标 ID
        target_user_id: 目标用户 ID
        detail: 脱敏变更摘要
    """
    actor_user_id, actor_role = _actor_fields(operator)
    event = AuthzAuditEvent(
        scope=SCOPE_ORGANIZATION if org_id else SCOPE_PLATFORM,
        org_id=org_id,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        target_type=target_type,
        target_id=target_id,
        target_user_id=target_user_id,
        detail=detail or {},
    )

    if is_authz_audit_required():
        await uow.authz_audit.add(event)
        return

    session = getattr(uow, "db_session", None)
    try:
        if session is None:
            await uow.authz_audit.add(event)
            return
        async with session.begin_nested():
            await uow.authz_audit.add(event)
    except Exception as exc:  # noqa: BLE001 - best-effort 审计不得阻断业务
        logger.warning(
            "authz audit write failed (best-effort): action=%s actor=%s org=%s error=%s",
            action, actor_user_id, org_id, exc,
        )


async def query_audit_events(
        uow_factory: Callable[[], IUnitOfWork],        *,
        operator: User,
        org_id: Optional[str] = None,
        action: Optional[str] = None,
        actor_user_id: Optional[str] = None,
        target_user_id: Optional[str] = None,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        offset: int = 0,
        limit: int = 50,
) -> Tuple[List[AuthzAuditEvent], int]:
    """按作用域查询授权审计

    Args:
        uow_factory: 工作单元工厂
        operator: 当前用户
        org_id: 组织 ID；传入时强制按组织过滤并校验访问权限
        action: 动作筛选
        actor_user_id: 操作者筛选
        target_user_id: 目标用户筛选
        start: 起始时间
        end: 结束时间
        offset: 偏移量
        limit: 返回数量上限

    Returns:
        审计事件与总数
    """
    async with uow_factory() as uow:
        if org_id is not None:
            await require_organization_access(uow, operator, org_id, "org.audit.read")
        events, total = await uow.authz_audit.list_events(
            scope=None if org_id else SCOPE_PLATFORM,
            org_id=org_id,
            action=action,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            start=start,
            end=end,
            offset=offset,
            limit=limit,
        )
    logger.info(
        "authz audit queried: operator=%s org=%s action=%s count=%s",
        operator.id, org_id or "-", action or "-", total,
    )
    return events, total


class AuthzAuditQueryService:
    """授权审计查询服务（接口层门面）"""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        """装配 UoW 工厂

        Args:
            uow_factory: 工作单元工厂
        """
        self._uow_factory = uow_factory

    async def query(
            self,
            *,
            operator: User,
            org_id: Optional[str] = None,
            action: Optional[str] = None,
            actor_user_id: Optional[str] = None,
            target_user_id: Optional[str] = None,
            start: Optional[datetime] = None,
            end: Optional[datetime] = None,
            offset: int = 0,
            limit: int = 50,
    ) -> Tuple[List[AuthzAuditEvent], int]:
        """查询授权审计事件

        Args:
            operator: 当前用户
            org_id: 组织 ID；传入时强制按组织过滤
            action: 动作筛选
            actor_user_id: 操作者筛选
            target_user_id: 目标用户筛选
            start: 起始时间
            end: 结束时间
            offset: 偏移量
            limit: 返回数量上限
        """
        return await query_audit_events(
            self._uow_factory,
            operator=operator,
            org_id=org_id,
            action=action,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            start=start,
            end=end,
            offset=offset,
            limit=limit,
        )

