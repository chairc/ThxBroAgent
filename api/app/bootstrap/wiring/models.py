#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""模型目录服务装配。

把平台配置（私网 Base URL 开关、个人模型上限）注入应用服务；
UoW 与仓储实现由基础设施层提供。
"""
import logging

from app.application.app_config.catalog.model_catalog_service import ModelCatalogService
from app.application.app_config.usage.model_usage_service import ModelUsageService
from app.core.config import get_settings
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)


def get_model_catalog_service() -> ModelCatalogService:
    """构建模型目录服务"""
    settings = get_settings()
    return ModelCatalogService(
        uow_factory=get_uow,
        allow_private_base_url=settings.model_allow_private_base_url,
        personal_model_limit=settings.model_personal_max_count,
    )


def get_model_usage_service() -> ModelUsageService:
    """构建模型用量服务"""
    return ModelUsageService(uow_factory=get_uow)
