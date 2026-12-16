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

"""系统设置Postgres仓储实现"""
import logging
from typing import Any, Dict, List

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.admin.repositories.system_setting_repository import ISystemSettingRepository
from app.infrastructure.persistence.admin.models.system_setting import SystemSettingModel

logger = logging.getLogger(__name__)


class DBSystemSettingRepository(ISystemSettingRepository):
    """基于Postgres的系统设置仓储"""

    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def get_all(self) -> Dict[str, Any]:
        """查询全部系统设置
        """
        result = await self.db_session.execute(select(SystemSettingModel))
        return {model.key: model.value for model in result.scalars().all()}

    async def upsert_many(self, values: Dict[str, Any], updated_by: str | None = None) -> None:
        """批量新增或更新记录

        Args:
            values: 字段键值对
            updated_by: 参数
        """
        if not values:
            return
        for key, value in values.items():
            stmt = insert(SystemSettingModel).values(key=key, value=value, updated_by=updated_by)
            stmt = stmt.on_conflict_do_update(
                index_elements=[SystemSettingModel.key],
                set_={"value": value, "updated_by": updated_by},
            )
            await self.db_session.execute(stmt)

    async def delete_many(self, keys: List[str]) -> int:
        """批量删除系统设置

        Args:
            keys: 参数
        """
        if not keys:
            return 0
        result = await self.db_session.execute(
            delete(SystemSettingModel).where(SystemSettingModel.key.in_(keys))
        )
        return int(result.rowcount or 0)
