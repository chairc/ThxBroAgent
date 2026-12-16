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

"""文件库权限规则。

统一解析用户对节点的有效权限：所有者 > 直接共享 > 祖先文件夹继承。
本模块只包含纯规则，不访问数据库；继承链由仓储提供。
"""
from typing import Optional

from app.domain.drive.models.drive import (
    PERMISSION_EDITOR,
    PERMISSION_OWNER,
    PERMISSION_VIEWER,
)

PERMISSION_RANK = {
    PERMISSION_VIEWER: 1,
    PERMISSION_EDITOR: 2,
    PERMISSION_OWNER: 3,
}


def normalize_permission(permission: Optional[str]) -> Optional[str]:
    """将权限值收敛为合法值

    Args:
        permission: 待校验权限

    Returns:
        合法权限字符串；非法或空值返回 None
    """
    return permission if permission in PERMISSION_RANK else None


def resolve_permission(
        owner_id: str,
        user_id: str,
        direct_permission: Optional[str] = None,
        inherited_permission: Optional[str] = None,
) -> Optional[str]:
    """解析用户对节点的有效权限

    Args:
        owner_id: 节点归属用户
        user_id: 当前用户
        direct_permission: 直接共享权限
        inherited_permission: 祖先文件夹继承权限

    Returns:
        有效权限(owner/editor/viewer)；无权限返回 None
    """
    if user_id and user_id == owner_id:
        return PERMISSION_OWNER

    candidates = [
        permission
        for permission in (
            normalize_permission(direct_permission),
            normalize_permission(inherited_permission),
        )
        if permission is not None
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda item: PERMISSION_RANK[item])


def has_permission(permission: Optional[str], required: str) -> bool:
    """判断有效权限是否达到所需级别

    Args:
        permission: 有效权限
        required: 所需最低权限

    Returns:
        bool: 达到或超过所需级别返回 True
    """
    current = normalize_permission(permission)
    target = normalize_permission(required)
    if current is None or target is None:
        return False
    return PERMISSION_RANK[current] >= PERMISSION_RANK[target]


def can_write(permission: Optional[str]) -> bool:
    """判断权限是否允许修改正文

    Args:
        permission: 有效权限
    """
    return has_permission(permission, PERMISSION_EDITOR)


def is_owner(permission: Optional[str]) -> bool:
    """判断权限是否为所有者

    Args:
        permission: 有效权限
    """
    return normalize_permission(permission) == PERMISSION_OWNER
