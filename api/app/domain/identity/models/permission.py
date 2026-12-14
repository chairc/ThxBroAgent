#!/usr/bin/env python
# -*- coding: utf-8 -*-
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
    """判断权限码是否可由组织角色配置（组织面或业务能力）

    Args:
        code: 权限码
    """
    return resolve_permission_surface(code) != PermissionSurface.ADMIN.value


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
