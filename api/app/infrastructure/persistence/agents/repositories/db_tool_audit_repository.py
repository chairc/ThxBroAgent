#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Q3工具治理: 工具调用审计数据库仓储"""
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.agents.models.tool_audit import ToolAuditLog
from app.infrastructure.persistence.agents.models.tool_audit import ToolAuditLogModel


class DBToolAuditRepository:
    """工具调用审计数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    async def add(self, log: ToolAuditLog) -> None:
        """新增关联记录

        Args:
            log: 参数
        """
        self.db_session.add(ToolAuditLogModel.from_domain(log))

    async def get_latest(
        self, session_id: str, tool_name: str, args_digest: str,
    ) -> Optional[ToolAuditLog]:
        """读取最新记录

        Args:
            session_id: 会话 ID
            tool_name: 参数
            args_digest: 参数
        """
        stmt = (
            select(ToolAuditLogModel)
            .where(
                ToolAuditLogModel.session_id == session_id,
                ToolAuditLogModel.tool_name == tool_name,
                ToolAuditLogModel.args_digest == args_digest,
            )
            .order_by(ToolAuditLogModel.created_at.desc(), ToolAuditLogModel.id.desc())
            .limit(1)
        )
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()
        return record.to_domain() if record is not None else None
