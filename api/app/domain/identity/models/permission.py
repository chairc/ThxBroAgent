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
