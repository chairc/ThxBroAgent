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

"""有效权限解析（纯函数）。

有效权限 = 平台身份特权 ∪ 角色权限并集：
- 超级管理员拥有全部权限（需要调用方提供完整权限码集合）；
- 平台管理员与普通用户只取角色授予的并集；
- 计划权益不参与权限计算（计划不是角色）。
"""
from typing import Iterable, List, Optional

from app.domain.identity.models.permission import (
    is_asset_permission_code,
    is_platform_privileged_code,
)
from app.domain.identity.models.role import Role, UserRoleAssignment

SUPER_ADMIN_ROLE = "super_admin"
USER_ROLE = "user"
SCOPE_PLATFORM = "platform"
SCOPE_ORGANIZATION = "organization"
MANAGER_ROLE_KEYS = frozenset({"owner", "admin"})


def resolve_platform_user_permission_codes(platform_roles: Iterable[Role]) -> List[str]:
    """读取平台内置 user 角色的权限码

    组织作用域的前台 `asset.*` 码以平台内置 user 角色（普通用户身份）的
    勾选结果作为可配置范围与生效上限

    Args:
        platform_roles: 平台角色列表

    Returns:
        平台内置 user 角色的权限码；缺失时返回空列表
    """
    for role in platform_roles:
        if role.scope == "platform" and role.key == USER_ROLE:
            return list(role.permission_codes)
    return []


def _drop_platform_privileged_codes(platform_role: str, codes: Iterable[str]) -> List[str]:
    """剔除普通用户不应持有的平台管理面权限码

    平台管理员可通过角色授予获得 `page.admin.*` / `admin.*`；
    普通用户（含组织 owner/admin）即使被误授予也不生效。

    Args:
        platform_role: 平台身份（super_admin/admin/user）
        codes: 待过滤的权限码

    Returns:
        过滤后的权限码（保持原顺序去重后的语义由调用方排序）
    """
    if platform_role != USER_ROLE:
        return list(codes)
    return [code for code in codes if not is_platform_privileged_code(code)]


def resolve_manageable_org_ids(assignments: Iterable[UserRoleAssignment]) -> set[str]:
    """解析用户以 owner/admin 身份加入的组织集合

    Args:
        assignments: 用户角色授予（含角色详情）

    Returns:
        组织 ID 集合；平台级授予（org_id 为空）不参与
    """
    return {
        assignment.org_id
        for assignment in assignments
        if assignment.org_id and assignment.role.key in MANAGER_ROLE_KEYS
    }



def resolve_effective_permission_codes(
    platform_role: str,
    assignments: Iterable[UserRoleAssignment],
    all_permission_codes: Optional[Iterable[str]] = None,
) -> List[str]:
    """计算用户的有效权限码（去重并排序）

    Args:
        platform_role: 平台身份（super_admin/admin/user）
        assignments: 用户角色授予（含角色权限码）
        all_permission_codes: 全量权限码；仅超级管理员特权需要

    Returns:
        去重并按字典序排序的权限码列表
    """
    if platform_role == SUPER_ADMIN_ROLE and all_permission_codes is not None:
        return sorted(set(all_permission_codes))

    codes: set[str] = set()
    for assignment in assignments:
        codes.update(assignment.role.permission_codes)
    return sorted(_drop_platform_privileged_codes(platform_role, codes))


def resolve_scoped_permission_codes(
    platform_role: str,
    platform_role_codes: Iterable[str],
    assignments: Iterable[UserRoleAssignment],
    org_id: Optional[str] = None,
    scope: str = SCOPE_PLATFORM,
    all_permission_codes: Optional[Iterable[str]] = None,
    platform_user_codes: Optional[Iterable[str]] = None,
) -> List[str]:
    """按作用域计算用于接口鉴权的有效权限码（去重并排序）

    与预览用的 `resolve_effective_permission_codes` 不同，本函数不会把
    其他组织的授予并入平台作用域，避免"某组织内的自定义角色"影响平台级接口；
    组织作用域中，`asset.*` 码仅取目标组织授予且属于平台内置 user 角色权限码
    （`platform_user_codes`）的部分，平台角色/平台级授予的 asset 码不直接并入；
    非 asset 码保持平台角色码、平台级授予与目标组织授予的并集

    Args:
        platform_role: 平台身份（super_admin/admin/user）
        platform_role_codes: 平台角色自身勾选的权限码
        assignments: 用户角色授予（含角色权限码）
        org_id: 组织作用域；scope=organization 时生效
        scope: 作用域（platform=平台级；organization=组织级）
        all_permission_codes: 全量权限码；仅超级管理员特权需要
        platform_user_codes: 平台内置 user 角色权限码（组织 asset 码的上限）

    Returns:
        去重并按字典序排序的权限码列表
    """
    if platform_role == SUPER_ADMIN_ROLE and all_permission_codes is not None:
        return sorted(set(all_permission_codes))

    if scope == SCOPE_ORGANIZATION:
        ceiling = {
            code for code in (platform_user_codes or ())
            if is_asset_permission_code(code)
        }
        codes: set[str] = {
            code for code in platform_role_codes
            if not is_asset_permission_code(code)
        }
        for assignment in assignments:
            if assignment.org_id is None:
                codes.update(
                    code for code in assignment.role.permission_codes
                    if not is_asset_permission_code(code)
                )
            elif org_id is not None and assignment.org_id == org_id:
                for code in assignment.role.permission_codes:
                    if is_asset_permission_code(code):
                        if code in ceiling:
                            codes.add(code)
                    else:
                        codes.add(code)
        return sorted(_drop_platform_privileged_codes(platform_role, codes))

    codes = set(platform_role_codes)
    for assignment in assignments:
        if assignment.org_id is None:
            codes.update(assignment.role.permission_codes)
    return sorted(_drop_platform_privileged_codes(platform_role, codes))
