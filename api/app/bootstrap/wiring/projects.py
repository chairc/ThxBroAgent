#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""项目域服务装配。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging

from app.application.projects.service import ProjectService
from app.infrastructure.storage.postgres import get_uow
from app.infrastructure.storage.session_list_cache import notify_session_list_updated

logger = logging.getLogger(__name__)


def get_project_service() -> ProjectService:
    """获取项目服务(项目CRUD + 会话归属调整, 仅操作当前登录用户自身数据)"""
    return ProjectService(
        uow_factory=get_uow,
        session_list_notifier=notify_session_list_updated,
    )
