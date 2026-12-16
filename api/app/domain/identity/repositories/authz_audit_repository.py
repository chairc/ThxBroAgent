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

"""授权审计仓储端口。

只提供追加与按条件分页读取，不提供更新 / 删除，保证审计可追溯。
"""
from datetime import datetime
from typing import List, Optional, Protocol, Tuple

from app.domain.identity.models.authz_audit import AuthzAuditEvent


class AuthzAuditRepository(Protocol):
    """授权审计仓储协议"""

    async def add(self, event: AuthzAuditEvent) -> None:
        """追加一条审计事件

        Args:
            event: 审计事件
        """
        ...

    async def list_events(
            self,
            *,
            scope: Optional[str] = None,
            org_id: Optional[str] = None,
            action: Optional[str] = None,
            actor_user_id: Optional[str] = None,
            target_user_id: Optional[str] = None,
            start: Optional[datetime] = None,
            end: Optional[datetime] = None,
            offset: int = 0,
            limit: int = 50,
    ) -> Tuple[List[AuthzAuditEvent], int]:
        """按条件分页查询审计事件

        Args:
            scope: 作用域筛选
            org_id: 组织筛选（组织查询强制传入）
            action: 动作筛选
            actor_user_id: 操作者筛选
            target_user_id: 目标用户筛选
            start: 起始时间
            end: 结束时间
            offset: 偏移量
            limit: 返回数量上限

        Returns:
            事件列表与总数
        """
        ...
