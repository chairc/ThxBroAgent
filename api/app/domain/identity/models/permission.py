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

"""权限码领域模型

权限是动作许可的最小单位，编码为 `<resource>.<action>`；
权限不绑定用户，只能通过角色被授予（见 models/role.py）。
"""
from enum import Enum

from pydantic import BaseModel, Field


class PermissionCategory(str, Enum):
    """权限分类（用于界面分组）"""

    ORGANIZATION = "organization"
    ASSET = "asset"
    LIBRARY = "library"
    SESSION = "session"
    ADMIN = "admin"
    BILLING = "billing"


class PermissionSurface(str, Enum):
    """权限码所属作用面（用于平台/组织目录隔离）"""

    ADMIN = "admin"
    ORGANIZATION = "organization"
    BUSINESS = "business"


_ADMIN_CODE_PREFIXES = ("page.admin.", "admin.")
_ORGANIZATION_CODE_PREFIXES = ("page.organization.", "org.")
ASSET_CODE_PREFIX = "asset."
# 角色配置范围：平台角色 = 管理面 + 资产业务码 + 计划/订阅管理；组织角色 = 组织面 + 资产业务码
_PLATFORM_ROLE_CODE_PREFIXES = (*_ADMIN_CODE_PREFIXES, ASSET_CODE_PREFIX)
_PLATFORM_ROLE_EXACT_CODES = frozenset({"billing.plan.manage"})
_ORGANIZATION_ROLE_CODE_PREFIXES = (*_ORGANIZATION_CODE_PREFIXES, ASSET_CODE_PREFIX)


def is_asset_permission_code(code: str) -> bool:
    """判断权限码是否属于前台资产域（`asset.*`）

    Args:
        code: 权限码
    """
    return code.startswith(ASSET_CODE_PREFIX)


def resolve_permission_surface(code: str) -> str:
    """按权限码前缀解析所属作用面

    Args:
        code: 权限码（`page.*` 或 `<resource>.<action>`）

    Returns:
        `admin` / `organization` / `business` 三值之一
    """
    if code.startswith(_ADMIN_CODE_PREFIXES):
        return PermissionSurface.ADMIN.value
    if code.startswith(_ORGANIZATION_CODE_PREFIXES):
        return PermissionSurface.ORGANIZATION.value
    return PermissionSurface.BUSINESS.value


def is_platform_privileged_code(code: str) -> bool:
    """判断权限码是否属于平台管理面（普通用户不可持有）

    Args:
        code: 权限码
    """
    return resolve_permission_surface(code) == PermissionSurface.ADMIN.value


def is_organization_configurable_code(code: str) -> bool:
    """判断权限码是否可由组织角色配置（org.* / page.organization.* / asset.*）

    Args:
        code: 权限码
    """
    return code.startswith(_ORGANIZATION_ROLE_CODE_PREFIXES)


def is_platform_role_configurable_code(code: str) -> bool:
    """判断权限码是否可由平台角色配置（admin.* / page.admin.* / asset.* / billing.plan.manage）

    Args:
        code: 权限码
    """
    return code in _PLATFORM_ROLE_EXACT_CODES or code.startswith(_PLATFORM_ROLE_CODE_PREFIXES)


class Permission(BaseModel):
    """权限码领域模型"""

    code: str
    resource: str
    action: str
    category: str = PermissionCategory.ASSET.value
    name: str = ""
    description: str = ""
    is_builtin: bool = True

    model_config = {"from_attributes": True}
