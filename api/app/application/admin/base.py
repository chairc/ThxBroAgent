#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""管理端子服务基类：共享 UoW 工厂、提示词缓存与 logger。"""
import logging
from typing import Callable, Optional

from app.domain.ports.storage.session_prompt_cache import ISessionPromptCache
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger("app.application.admin.admin_service")


class AdminSubService:
    """管理端子服务基类"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            prompt_cache: Optional[ISessionPromptCache] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._prompt_cache = prompt_cache
