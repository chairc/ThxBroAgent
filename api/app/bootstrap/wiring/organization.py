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
