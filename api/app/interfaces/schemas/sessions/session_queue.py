#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""会话排队执行接口模型(P1-3)"""
from datetime import datetime
from typing import List

from pydantic import BaseModel, Field


class QueuedItemView(BaseModel):
    """排队条目视图(排队期间的消息摘要, 不含完整正文)"""

    id: str
    position: int = Field(description="位次(1=下一个执行)")
    status: str = Field(description="queued/claimed/running")
    preview: str = ""
    created_at: datetime
    attempts: int = 0


class SessionQueueView(BaseModel):
    """会话排队状态"""

    enabled: bool
    limits: dict = Field(default_factory=dict)
    items: List[QueuedItemView] = Field(default_factory=list)
