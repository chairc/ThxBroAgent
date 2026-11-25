#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""用户长期记忆域服务装配。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging
from typing import TYPE_CHECKING

from app.infrastructure.storage.postgres import get_uow

if TYPE_CHECKING:
    from app.application.memory.user.service import UserMemoryService

logger = logging.getLogger(__name__)


def get_user_memory_service() -> "UserMemoryService":
    """获取用户长期记忆服务(L2记忆闭环, 仅操作当前登录用户自身数据)"""
    from app.application.memory.user.service import UserMemoryService

    return UserMemoryService(uow_factory=get_uow)
