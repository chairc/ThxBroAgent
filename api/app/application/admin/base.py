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

"""管理端子服务基类：共享 UoW 工厂、提示词缓存与组织权限校验。"""
import logging
from datetime import datetime, timezone
from typing import Callable, Iterable, List, Optional

from app.application.errors.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
)
from app.core.i18n import localized
from app.domain.identity.models.organization import Organization, OrganizationMemberStatus
from app.domain.identity.models.user import User, UserRole
from app.domain.identity.services.access_resolver import (
    SCOPE_ORGANIZATION,
    SCOPE_PLATFORM,
    resolve_platform_user_permission_codes,
    resolve_scoped_permission_codes,
)
from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger("app.application.admin.admin_service")


def parse_iso_datetime(value: Optional[str]) -> Optional[datetime]:
    """解析 ISO8601 时间为库内使用的无时区时间

    Args:
        value: ISO8601 字符串，可空

    Returns:
        无时区 datetime；入参为空时返回 None

    Raises:
        BadRequestError: 格式非法
    """
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BadRequestError(f"Invalid ISO8601 datetime: {value}") from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def iso_utc(value: Optional[datetime]) -> Optional[str]:
    """把库内无时区时间按 UTC 序列化为 ISO8601 字符串

    Args:
        value: 库内时间，可空

    Returns:
        带 +00:00 后缀的 ISO8601 字符串；入参为空时返回 None
    """
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


class AdminSubService:
    """管理端子服务基类"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            prompt_cache: Optional[ISessionPromptCache] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._prompt_cache = prompt_cache


async def effective_org_permission_codes(
        uow: IUnitOfWork, operator: User, org_id: str,
) -> List[str]:
    """计算操作者在指定组织内的有效权限码

    Args:
        uow: 工作单元
        operator: 操作者
        org_id: 组织 ID

    Returns:
        组织作用域权限码；超管返回全量
    """
    all_codes = [item.code for item in await uow.access_control.list_permissions()]
    if operator.role is UserRole.SUPER_ADMIN:
        return sorted(set(all_codes))
    platform_roles = await uow.access_control.list_platform_roles()
    platform_role = next(
        (role for role in platform_roles if role.key == operator.role.value), None,
    )
    platform_user_codes = resolve_platform_user_permission_codes(platform_roles)
    assignments = await uow.access_control.list_user_assignments(operator.id)
    return resolve_scoped_permission_codes(
        platform_role=operator.role.value,
        platform_role_codes=platform_role.permission_codes if platform_role else [],
        assignments=assignments,
        org_id=org_id,
        scope=SCOPE_ORGANIZATION,
        all_permission_codes=all_codes,
        platform_user_codes=platform_user_codes,
    )


async def effective_platform_permission_codes(
        uow: IUnitOfWork, operator: User,
) -> List[str]:
    """计算操作者在平台作用域的有效权限码

    Args:
        uow: 工作单元
        operator: 操作者

    Returns:
        平台作用域权限码；超管返回全量
    """
    all_codes = [item.code for item in await uow.access_control.list_permissions()]
    if operator.role is UserRole.SUPER_ADMIN:
        return sorted(set(all_codes))
    platform_roles = await uow.access_control.list_platform_roles()
    platform_role = next(
        (role for role in platform_roles if role.key == operator.role.value), None,
    )
    assignments = await uow.access_control.list_user_assignments(operator.id)
    return resolve_scoped_permission_codes(
        platform_role=operator.role.value,
        platform_role_codes=platform_role.permission_codes if platform_role else [],
        assignments=assignments,
        scope=SCOPE_PLATFORM,
        all_permission_codes=all_codes,
    )


async def require_organization_access(
        uow: IUnitOfWork, operator: User, org_id: str, code: str,
) -> Organization:
    """校验操作者对目标组织的访问权限

    平台管理员（role=admin）视为跨组织只读查看者：与超管一样免成员关系
    与组织权限码；写操作由接口层策略（成员关系 + 组织权限码）先行拒绝。

    Args:
        uow: 工作单元
        operator: 操作者
        org_id: 组织 ID
        code: 所需权限码

    Returns:
        目标组织

    Raises:
        NotFoundError: 组织不存在
        ForbiddenError: 非成员或缺少权限码
    """
    organization = await uow.organization.get_by_id(org_id)
    if organization is None:
        raise NotFoundError(localized("Organization [{org_id}] not found", org_id=org_id))
    if operator.role in (UserRole.SUPER_ADMIN, UserRole.ADMIN):
        return organization
    member = await uow.organization.get_member(org_id, operator.id)
    if member is None or member.status is not OrganizationMemberStatus.ACTIVE:
        raise ForbiddenError(localized("You do not have permission to manage this organization"))
    codes = await effective_org_permission_codes(uow, operator, org_id)
    if code not in codes:
        raise ForbiddenError(localized("You do not have permission to perform this action"))
    return organization


async def ensure_permission_subset(
        uow: IUnitOfWork, operator: User, org_id: str, codes: Iterable[str],
) -> None:
    """确保操作者只授予自己拥有的权限（超管除外）

    Args:
        uow: 工作单元
        operator: 操作者
        org_id: 组织 ID
        codes: 待授予权限码

    Raises:
        ForbiddenError: 待授予权限超出操作者有效权限
    """
    if operator.role is UserRole.SUPER_ADMIN:
        return
    granted = set(codes)
    if not granted:
        return
    owned = set(await effective_org_permission_codes(uow, operator, org_id))
    if not granted.issubset(owned):
        raise ForbiddenError(localized("You cannot grant permissions you do not own"))


async def ensure_platform_permission_subset(
        uow: IUnitOfWork, operator: User, codes: Iterable[str],
) -> None:
    """确保操作者在平台作用域只授予自己拥有的权限（超管除外）

    Args:
        uow: 工作单元
        operator: 操作者
        codes: 待授予权限码

    Raises:
        ForbiddenError: 待授予权限超出操作者平台有效权限
    """
    if operator.role is UserRole.SUPER_ADMIN:
        return
    granted = set(codes)
    if not granted:
        return
    owned = set(await effective_platform_permission_codes(uow, operator))
    if not granted.issubset(owned):
        raise ForbiddenError(localized("You cannot grant permissions you do not own"))
