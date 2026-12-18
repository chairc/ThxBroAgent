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

"""技能中心仓储协议 - 统一技能/版本/资源/用户状态/统计的持久化抽象

约定:
- 所有查询默认排除 archived(软删除)条目, 管理端可显式指定
- 技能名称不作为主键, 统一使用 skill_id
- 属主过滤在仓储层强制(个人技能只能由属主/管理员访问)
"""
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple

from app.domain.skills.models.skill_catalog import (
    SkillAsset,
    SkillRecord,
    SkillStats,
    SkillUserState,
    SkillVersion,
)


class SkillCatalogRepository(ABC):
    """技能中心仓储协议"""

    # ── 技能查询 ──────────────────────────────────────────
    @abstractmethod
    async def list_skills(
            self,
            *,
            viewer_user_id: str,
            is_admin: bool = False,
            q: str = "",
            scope: str = "",
            source_type: str = "",
            category: str = "",
            tag: str = "",
            status: str = "",
            owner_user_id: str = "",
            include_archived: bool = False,
            include_disabled: bool = True,
            sort: str = "updated",
            page: int = 1,
            page_size: int = 20,
    ) -> Tuple[List[SkillRecord], int]:
        """列出技能

        Args:
            viewer_user_id: 参数
            is_admin: 参数
            q: 搜索关键词
            scope: 作用域
            source_type: 参数
            category: 参数
            tag: 参数
            status: 状态
            owner_user_id: 归属用户 ID
            include_archived: 参数
            include_disabled: 是否包含已停用技能
            sort: 参数
            page: 页码
            page_size: 每页数量
        """

    @abstractmethod
    async def get_skill(self, skill_id: str, include_content: bool = True) -> Optional[SkillRecord]:
        """查询技能

        Args:
            skill_id: 技能 ID
            include_content: 参数
        """

    @abstractmethod
    async def get_by_name(
            self, name: str, owner_user_id: str = "", include_content: bool = True,
            include_archived: bool = False,
    ) -> Optional[SkillRecord]:
        """按名称查询技能目录

        Args:
            name: 名称
            owner_user_id: 归属用户 ID
            include_content: 参数
            include_archived: 是否包含归档记录(归档仍占用唯一名称, 创建前需一并判重)
        """

    @abstractmethod
    async def list_by_owner(
            self, user_id: str, include_content: bool = False, limit: int = 200,
    ) -> List[SkillRecord]:
        """按归属列出技能目录

        Args:
            user_id: 用户 ID
            include_content: 参数
            limit: 返回数量上限
        """

    @abstractmethod
    async def count_personal_by_owner(
            self, owner_user_id: str, include_archived: bool = True,
    ) -> int:
        """统计归属方的个人资产数

        Args:
            owner_user_id: 归属用户 ID
            include_archived: 参数
        """

    @abstractmethod
    async def archive_personal_by_owner(self, owner_user_id: str) -> int:
        """按归属归档个人资产

        Args:
            owner_user_id: 归属用户 ID
        """

    @abstractmethod
    async def count_personal_by_owner_grouped(self) -> List[Tuple[str, int]]:
        """按属主分组统计个人技能数(资产总览, 避免 N+1)"""

    @abstractmethod
    async def list_reviews(
            self, review_status: str, page: int = 1, page_size: int = 20,
    ) -> Tuple[List[SkillRecord], int]:
        """列出审核记录

        Args:
            review_status: 参数
            page: 页码
            page_size: 每页数量
        """

    @abstractmethod
    async def set_version_review_status(self, version_id: str, review_status: str) -> bool:
        """设置版本审核状态

        Args:
            version_id: 版本 ID
            review_status: 参数
        """

    @abstractmethod
    async def count_orphan_skills(self) -> int:
        """统计属主已不存在的个人技能(孤儿资产报告)"""

    @abstractmethod
    async def list_orphan_skill_sample(
            self, limit: int = 20,
    ) -> List[Tuple[str, str, str]]:
        """抽样列出无归属技能

        Args:
            limit: 返回数量上限
        """

    @abstractmethod
    async def archive_orphan_skills(self) -> int:
        """批量归档属主已不存在的个人技能(不删数据), 返回归档条数"""

    @abstractmethod
    async def list_installed(self, user_id: str, limit: int = 200) -> List[SkillRecord]:
        """列出已安装技能

        Args:
            user_id: 用户 ID
            limit: 返回数量上限
        """

    @abstractmethod
    async def list_favorites(self, user_id: str, limit: int = 200) -> List[SkillRecord]:
        """列出收藏记录

        Args:
            user_id: 用户 ID
            limit: 返回数量上限
        """

    @abstractmethod
    async def list_installed_paged(
            self, user_id: str, page: int = 1, page_size: int = 20, q: str = "",
    ) -> Tuple[List[SkillRecord], int]:
        """分页列出已安装技能

        Args:
            user_id: 用户 ID
            page: 页码
            page_size: 每页数量
            q: 搜索关键词
        """

    @abstractmethod
    async def list_favorites_paged(
            self, user_id: str, page: int = 1, page_size: int = 20, q: str = "",
    ) -> Tuple[List[SkillRecord], int]:
        """分页列出收藏记录

        Args:
            user_id: 用户 ID
            page: 页码
            page_size: 每页数量
            q: 搜索关键词
        """

    # ── 写入 ──────────────────────────────────────────────
    @abstractmethod
    async def create_skill(
            self,
            skill: SkillRecord,
            version: SkillVersion,
            assets: Optional[List[SkillAsset]] = None,
    ) -> SkillRecord:
        """创建技能

        Args:
            skill: 参数
            version: 参数
            assets: 参数
        """

    @abstractmethod
    async def create_version(
            self,
            skill_id: str,
            version: SkillVersion,
            assets: Optional[List[SkillAsset]] = None,
            change_note: str = "",
            author_user_id: str = "",
            publish: bool = True,
    ) -> SkillVersion:
        """创建版本

        Args:
            skill_id: 技能 ID
            version: 参数
            assets: 参数
            change_note: 参数
            author_user_id: 参数
            publish: 参数
        """

    @abstractmethod
    async def update_skill_fields(
            self, skill_id: str, **fields,
    ) -> Optional[SkillRecord]:
        """更新技能字段

        Args:
            skill_id: 技能 ID
        """

    @abstractmethod
    async def archive_skill(self, skill_id: str) -> bool:
        """归档技能

        Args:
            skill_id: 技能 ID
        """

    # ── 版本与资源 ────────────────────────────────────────
    @abstractmethod
    async def list_versions(self, skill_id: str) -> List[SkillVersion]:
        """列出版本

        Args:
            skill_id: 技能 ID
        """

    @abstractmethod
    async def get_version(self, version_id: str) -> Optional[SkillVersion]:
        """查询版本

        Args:
            version_id: 版本 ID
        """

    @abstractmethod
    async def list_assets(self, skill_id: str, version_id: Optional[str] = None) -> List[SkillAsset]:
        """查询资产列表

        Args:
            skill_id: 技能 ID
            version_id: 版本 ID
        """

    @abstractmethod
    async def read_asset(self, skill_id: str, version_id: str, relative_path: str) -> Optional[SkillAsset]:
        """读取资产内容

        Args:
            skill_id: 技能 ID
            version_id: 版本 ID
            relative_path: 参数
        """

    @abstractmethod
    async def list_asset_meta(self, skill_id: str, version_id: Optional[str] = None) -> List[SkillAsset]:
        """查询资产元信息

        Args:
            skill_id: 技能 ID
            version_id: 版本 ID
        """

    # ── 用户状态 ──────────────────────────────────────────
    @abstractmethod
    async def get_state(self, user_id: str, skill_id: str) -> Optional[SkillUserState]:
        """读取状态记录

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
        """

    @abstractmethod
    async def list_states(self, user_id: str) -> List[SkillUserState]:
        """列出状态记录

        Args:
            user_id: 用户 ID
        """

    @abstractmethod
    async def set_state(
            self,
            user_id: str,
            skill_id: str,
            *,
            installed: Optional[bool] = None,
            enabled: Optional[bool] = None,
            favorite: Optional[bool] = None,
    ) -> SkillUserState:
        """写入状态记录

        Args:
            user_id: 用户 ID
            skill_id: 技能 ID
            installed: 参数
            enabled: 是否启用
            favorite: 参数
        """

    # ── 统计 ──────────────────────────────────────────────
    @abstractmethod
    async def get_stats(self, skill_ids: List[str]) -> Dict[str, SkillStats]:
        """读取统计信息

        Args:
            skill_ids: 参数
        """

    @abstractmethod
    async def usage_stats_by_skill_id(self, limit: int = 50) -> List[Tuple[str, SkillStats]]:
        """按技能统计使用情况

        Args:
            limit: 返回数量上限
        """
