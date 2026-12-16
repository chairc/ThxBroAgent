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

"""管理端服务装配（用户/MCP/A2A/权限管理）。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging

from app.application.admin.service import AdminService
from app.application.admin.services.identity_provider_admin_service import (
    IdentityProviderAdminService,
)
from app.bootstrap.wiring.config import get_prompt_cache
from app.infrastructure.external.sso.providers.registry import (
    get_third_party_provider,
    list_supported_codes,
)
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)


def get_admin_service() -> AdminService:
    """获取系统管理服务(用户/MCP/A2A/权限管理)"""
    return AdminService(
        uow_factory=get_uow,
        prompt_cache=get_prompt_cache(),
    )


def get_identity_provider_admin_service() -> IdentityProviderAdminService:
    """获取第三方登录平台配置管理服务（超管）"""
    return IdentityProviderAdminService(
        uow_factory=get_uow,
        provider_resolver=get_third_party_provider,
        supported_codes=list_supported_codes,
    )
