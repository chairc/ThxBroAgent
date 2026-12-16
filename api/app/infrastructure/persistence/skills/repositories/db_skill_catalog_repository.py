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

"""技能中心Postgres仓储实现

说明:
- 统一技能/版本/资源/用户状态存储, 版本不可变
- 列表默认排除 archived; 个人技能通过 owner_user_id 过滤
- 统计按稳定 skill_id 聚合, 兼容旧 skill_usages 记录
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.skills.repositories.skill_catalog_repository import SkillCatalogRepository
from app.infrastructure.persistence.skills.repositories.skill_catalog_queries import SkillCatalogQueriesMixin
from app.infrastructure.persistence.skills.repositories.skill_version_assets import SkillVersionAssetsMixin
from app.infrastructure.persistence.skills.repositories.skill_user_state import SkillUserStateMixin
from app.infrastructure.persistence.skills.repositories.skill_catalog_stats import SkillCatalogStatsMixin

class DBSkillCatalogRepository(
        # mixin 必须排在抽象基类之前: ABC 中的 abstractmethod 会遮蔽同名实现,
        # MRO 顺序颠倒会残留未实现的抽象方法, 实例化时报 TypeError
        SkillCatalogQueriesMixin,
        SkillVersionAssetsMixin,
        SkillUserStateMixin,
        SkillCatalogStatsMixin,
        SkillCatalogRepository,
):
    """基于Postgres的技能中心仓储"""

    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    # ── 查询 ──────────────────────────────────────────────

    # ── 写入 ──────────────────────────────────────────────

    # ── 版本与资源 ────────────────────────────────────────

    # ── 用户状态 ──────────────────────────────────────────

    # ── 统计 ──────────────────────────────────────────────

