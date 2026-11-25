#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Q3工具治理: 工具调用审计仓储协议"""
from typing import Optional, Protocol

from app.domain.agents.models.tool_audit import ToolAuditLog


class ToolAuditRepository(Protocol):
    """工具调用审计留痕仓储协议"""

    async def add(self, log: ToolAuditLog) -> None:
        """新增关联记录

        Args:
            log: 参数
        """
        ...

    async def get_latest(
        self, session_id: str, tool_name: str, args_digest: str,
    ) -> Optional[ToolAuditLog]:
        """读取最新记录

        Args:
            session_id: 会话 ID
            tool_name: 参数
            args_digest: 参数
        """
        ...
