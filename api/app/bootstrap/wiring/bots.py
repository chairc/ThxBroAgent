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

"""Bot 域装配：注册表/管理面/运行时/群聊编排。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging
from typing import TYPE_CHECKING

from app.bootstrap.wiring.sessions import get_session_service
from app.infrastructure.storage.postgres import get_uow

if TYPE_CHECKING:
    from app.application.bots.group.service import BotGroupService
    from app.application.bots.management.service import BotManagementService
    from app.application.bots.registry.service import BotRegistryService
    from app.application.bots.runtime.service import BotRuntimeService

logger = logging.getLogger(__name__)


def get_bot_registry_service() -> "BotRegistryService":
    """获取 Bot 注册表只读目录服务(U1; 受 BOT_REGISTRY_MODE 开关控制)"""
    from app.application.bots.registry.service import BotRegistryService

    return BotRegistryService(uow_factory=get_uow)


def get_bot_management_service() -> "BotManagementService":
    """获取 Bot 管理面服务(U3; 写操作要求 BOT_REGISTRY_MODE=on)"""
    from app.application.bots.management.service import BotManagementService

    return BotManagementService(uow_factory=get_uow)


def get_bot_runtime_service() -> "BotRuntimeService":
    """获取 Bot 运行时服务(U2; 受 BOT_RUNTIME_MODE 开关控制)"""
    from app.application.bots.runtime.service import BotRuntimeService

    return BotRuntimeService(
        uow_factory=get_uow,
        session_service=get_session_service(),
    )


def get_bot_group_service() -> "BotGroupService":
    """获取群聊编排服务(U4; 路由层用 BOT_RUNTIME_MODE 守卫)"""
    from app.application.bots.group.service import BotGroupService

    return BotGroupService(
        uow_factory=get_uow,
        session_service=get_session_service(),
    )
