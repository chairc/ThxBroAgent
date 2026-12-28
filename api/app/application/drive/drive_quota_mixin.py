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

"""文件库配额与用量 Mixin。

承载用量查询、跨域容量/用量写入口、重算、单用户配额设置与管理端分页汇总。
"""
from __future__ import annotations

from typing import List, Tuple

from app.core.features import is_library_quota_enforce_enabled
from app.domain.drive.models.drive import DriveQuota, DriveUsage


class DriveQuotaMixin:
    """文件库配额与用量管理"""

    async def get_usage(self, user_id: str) -> Tuple[DriveUsage, int, int]:
        """读取用量、配额与文件数

        Args:
            user_id: 当前用户

        Returns:
            (用量, 配额字节, 文件数)；配额为 0 表示不限
        """
        async with self._uow_factory() as uow:
            usage = await uow.drive.get_usage(user_id)
            quota_bytes = await self._resolve_quota(uow, user_id)
            file_count, _ = await uow.drive.sum_entry_sizes(user_id)
            return usage, quota_bytes, file_count

    async def ensure_capacity(self, user_id: str, delta_bytes: int) -> None:
        """校验用户是否有足够云空间(知识库等跨域写入使用)

        Args:
            user_id: 用户 ID
            delta_bytes: 预计新增字节

        Raises:
            QuotaExceededError: 超出配额
        """
        if delta_bytes <= 0 or not is_library_quota_enforce_enabled():
            return
        async with self._uow_factory() as uow:
            await self._ensure_capacity_in_uow(uow, user_id, delta_bytes)

    async def add_usage(self, user_id: str, delta_bytes: int) -> None:
        """累加用户用量(知识库等跨域写入使用)

        Args:
            user_id: 用户 ID
            delta_bytes: 增量字节(可为负)
        """
        if delta_bytes == 0:
            return
        async with self._uow_factory() as uow:
            await uow.drive.add_usage(user_id, delta_bytes)

    async def recompute_usage(self, user_id: str) -> DriveUsage:
        """按文件库与知识库实际占用重算用户用量

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            knowledge_bytes = await uow.knowledge.sum_document_bytes(user_id)
            return await uow.drive.recompute_usage(user_id, extra_bytes=knowledge_bytes)

    async def set_user_quota(
            self, user_id: str, quota_bytes: int, updated_by: str,
    ) -> DriveQuota:
        """设置单用户配额覆盖值

        Args:
            user_id: 目标用户
            quota_bytes: 配额字节(0=不限)
            updated_by: 修改人
        """
        async with self._uow_factory() as uow:
            return await uow.drive.set_quota(
                user_id, max(int(quota_bytes), 0), updated_by,
            )

    async def _collect_user_quotas(self, query: str = "") -> List[dict]:
        """收集用户用量与配额并按已用空间倒序排列

        Args:
            query: 用户名/手机号/邮箱模糊匹配

        Returns:
            用户配额字典列表(全量)
        """
        keyword = (query or "").strip().lower()
        async with self._uow_factory() as uow:
            users = await uow.user.get_all()
            rows = []
            for user in users:
                if keyword and not any(
                        keyword in (value or "").lower()
                        for value in (user.username, user.phone, user.email or "")
                ):
                    continue
                usage = await uow.drive.get_usage(user.id)
                quota_bytes = await self._resolve_quota(uow, user.id)
                file_count, _ = await uow.drive.sum_entry_sizes(user.id)
                rows.append({
                    "user_id": user.id,
                    "username": user.username,
                    "phone": user.phone,
                    "email": user.email or "",
                    "used_bytes": usage.used_bytes,
                    "quota_bytes": quota_bytes,
                    "file_count": file_count,
                })
        rows.sort(key=lambda item: item["used_bytes"], reverse=True)
        return rows

    async def list_user_quotas(self, query: str = "", limit: int = 100) -> List[dict]:
        """管理端：列出用户的用量与配额

        Args:
            query: 用户名/手机号/邮箱模糊匹配
            limit: 返回上限
        """
        rows = await self._collect_user_quotas(query)
        return rows[:max(1, min(limit, 500))]

    async def list_user_quotas_page(
            self, query: str = "", page: int = 1, page_size: int = 20,
    ) -> Tuple[List[dict], int]:
        """管理端：分页列出用户的用量与配额

        Args:
            query: 用户名/手机号/邮箱模糊匹配
            page: 页码(从1开始)
            page_size: 每页数量

        Returns:
            (当前页配额列表, 总条数)
        """
        rows = await self._collect_user_quotas(query)
        total = len(rows)
        start = (max(1, page) - 1) * page_size
        return rows[start:start + page_size], total
