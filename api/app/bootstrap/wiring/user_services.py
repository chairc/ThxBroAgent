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

"""用户自建 MCP/A2A 服务配置装配。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging
from typing import TYPE_CHECKING

from app.infrastructure.storage.postgres import get_uow

if TYPE_CHECKING:
    from app.application.user_services.service import UserServiceConfigService

logger = logging.getLogger(__name__)


def get_user_service_config_service() -> "UserServiceConfigService":
    """获取用户自建MCP/A2A服务配置服务(仅操作当前登录用户自身数据)"""
    from app.application.user_services.service import UserServiceConfigService

    return UserServiceConfigService(uow_factory=get_uow)
