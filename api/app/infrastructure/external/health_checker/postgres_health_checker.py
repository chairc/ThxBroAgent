#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Postgres 健康检查实现。

通过轻量查询探测数据库连通性并返回状态。
"""
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.ports.health.health_checker import HealthChecker
from app.domain.status.models.health_status import HealthStatus

logger = logging.getLogger(__name__)


class PostgresHealthChecker(HealthChecker):
    """Postgres健康检查器"""

    def __init__(self, db_session: AsyncSession) -> None:
        self._db_session = db_session

    async def check(self) -> HealthStatus:
        """执行一段简单的sql，用于判断数据库服务是否正常"""
        try:
            await self._db_session.execute(text("SELECT 1"))
            return HealthStatus(service="postgres", status="ok")
        except Exception as e:
            logger.error(f"Postgres health check failed: {str(e)}")
            return HealthStatus(
                service="postgres",
                status="error",
                details=str(e),
            )
