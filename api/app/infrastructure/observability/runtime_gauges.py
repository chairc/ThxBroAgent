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

"""运行时指标采集器(基础设施适配)

将 Pub/Sub 池、沙箱预热池、PostgreSQL 连接池的查询细节封装在基础设施层,
由装配层注入到共享指标模块,避免 core.metrics 直接依赖具体实现或私有属性。
"""
import logging
import re
from typing import Callable, Optional, Tuple

logger = logging.getLogger(__name__)

_POOL_STATUS_RE = re.compile(
    r"Pool size:\s*(\d+).*?Current Overflow:\s*(-?\d+).*?Checked Out:\s*(\d+)",
    re.DOTALL,
)


class RuntimeGaugeProvider:
    """运行时指标采集器"""

    def __init__(self, sandbox_pool_supplier: Optional[Callable] = None) -> None:
        self._sandbox_pool_supplier = sandbox_pool_supplier

    def pubsub_pool_status(self) -> Optional[Tuple[bool, int]]:
        """返回(是否可接受订阅, 订阅队列总数);不可用时返回None"""
        try:
            from app.infrastructure.storage.pubsub_pool import get_session_pubsub_pool
            pool = get_session_pubsub_pool()
            return pool.accepting, pool.subscriber_count()
        except Exception:
            return None

    def sandbox_pool_warm(self) -> Optional[int]:
        """返回预热池待命沙箱数;未启用/不可用时返回None"""
        try:
            pool = self._sandbox_pool_supplier() if self._sandbox_pool_supplier else None
            return pool.warm_count() if pool is not None else None
        except Exception:
            return None

    def db_pool_status(self) -> Optional[Tuple[int, int]]:
        """返回(连接池总量, 已借出连接数);不可用时返回None"""
        try:
            from app.infrastructure.storage.postgres import get_postgres
            status = get_postgres().pool_status()
            if not status:
                return None
            matched = _POOL_STATUS_RE.search(status)
            if not matched:
                return None
            size, overflow, checked_out = (int(g) for g in matched.groups())
            return size + max(overflow, 0), checked_out
        except Exception:
            return None
