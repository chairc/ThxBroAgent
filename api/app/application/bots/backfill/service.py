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

"""legacy A2A -> Bot 幂等回填服务

U1 迁移会执行同一套回填；该服务用于运维复跑与单元测试，
保证"迁移后新增的 A2A 连接"可以按相同规则补齐 legacy Bot。
"""
import logging
from datetime import datetime, timezone

from app.domain.bots.models.bot import LegacyBackfillReport
from app.domain.bots.compat.legacy_mapping import (
    build_legacy_bot_values,
    build_legacy_version_values,
)

logger = logging.getLogger(__name__)


class BotLegacyBackfillService:
    """存量 A2A 连接回填为 legacy Bot"""

    def __init__(self, uow_factory) -> None:
        self._uow_factory = uow_factory

    async def run(self) -> LegacyBackfillReport:
        """扫描全部 A2A 连接并幂等回填；重复执行不产生重复数据

        单条失败时整体回滚（fail-fast），运维修正后可直接重跑；读路径仍走
        `a2a_servers`，回填失败不影响现有 A2A 链路。
        """
        report = LegacyBackfillReport()
        async with self._uow_factory() as uow:
            servers = await uow.a2a_server.get_all()
            report.scanned_a2a_servers = len(servers)
            for server in servers:
                if await uow.bot.insert_legacy_bot(
                        build_legacy_bot_values(server)
                ):
                    report.created_bots += 1
                else:
                    report.skipped_existing_bots += 1

                version_values = build_legacy_version_values(server)
                version_values["published_at"] = _utc_now()
                if await uow.bot.insert_legacy_version(version_values):
                    report.created_versions += 1
            await uow.commit()
        return report


def _utc_now() -> datetime:
    """数据库统一存 naive UTC 时间"""
    return datetime.now(timezone.utc).replace(tzinfo=None)
