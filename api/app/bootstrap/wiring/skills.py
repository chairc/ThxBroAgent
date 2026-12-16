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

"""技能服务与技能中心服务的装配（数据库为唯一事实来源）。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging

from app.bootstrap.wiring.config import get_prompt_cache
from app.bootstrap.wiring.models import resolve_lightweight_llm_chain
from app.domain.skills.repositories.skill_repository import ISkillRepository
from app.domain.skills.services.skill_service import SkillService
from app.infrastructure.persistence.skills.repositories.db_skill_repository import (
    DatabaseSkillRepository,
)
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)


def get_skill_repository() -> ISkillRepository:
    """系统技能仓储: 数据库为生产唯一事实来源

    api/skills 目录仅作为迁移回退源(scripts/migrate_skills_to_db.py),
    运行时不读取文件系统, 避免多副本/容器挂载依赖。
    """
    from app.infrastructure.storage.postgres import get_session_factory

    return DatabaseSkillRepository(session_factory=get_session_factory())


def get_skill_service() -> SkillService:
    """获取技能服务
    """
    return SkillService(
        repository=get_skill_repository(),
        prompt_cache=get_prompt_cache(),
    )


async def get_skill_catalog_service():
    """技能中心服务(统一技能存储: 列表/版本/安装/收藏/上传/对话提炼)

    对话提炼档位链从模型目录解析, 解析失败降级空链(服务内回退原文模板草稿)。
    """
    from app.application.skills.service import SkillCatalogService

    try:
        llm_chain = await resolve_lightweight_llm_chain()
    except Exception as e:
        logger.warning(f"Skill extraction LLM resolution failed (falling back to original template): {e}")
        llm_chain = []
    return SkillCatalogService(
        uow_factory=get_uow,
        skill_service=get_skill_service(),
        llm=llm_chain[0] if llm_chain else None,
        fallback_llms=llm_chain[1:],
    )