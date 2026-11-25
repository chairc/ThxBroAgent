#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""管理端服务装配（用户/MCP/A2A/权限管理）。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging

from app.application.admin.service import AdminService
from app.bootstrap.wiring.config import get_prompt_cache
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)


def get_admin_service() -> AdminService:
    """获取系统管理服务(用户/MCP/A2A/权限管理)"""
    return AdminService(
        uow_factory=get_uow,
        prompt_cache=get_prompt_cache(),
    )
