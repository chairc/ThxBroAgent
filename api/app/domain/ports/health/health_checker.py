#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""健康检查端口。

抽象依赖组件（数据库、缓存等）的探活接口。
"""
from typing import Protocol

from app.domain.status.models.health_status import HealthStatus


class HealthChecker(Protocol):
    """服务健康检查协议"""

    async def check(self) -> HealthStatus:
        """用于检查对应的服务是否健康"""
        ...
