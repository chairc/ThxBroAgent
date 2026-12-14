#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""组织控制台服务装配。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
"""
import logging

from app.application.organization.service import OrganizationConsoleService
from app.bootstrap.wiring.config import get_prompt_cache
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)


def get_organization_console_service() -> OrganizationConsoleService:
    """获取组织控制台服务"""
    return OrganizationConsoleService(
        uow_factory=get_uow,
        prompt_cache=get_prompt_cache(),
    )
