#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""管理端配置 DTO。

定义 MCP/A2A 配置列表的响应结构。
"""
from typing import List

from pydantic import BaseModel, Field

from app.domain.app_config.models.app_config import (
    ListA2AServerItem,
    ListMCPServerItem,
)


class ListMCPServerResponse(BaseModel):
    """获取MCP服务列表响应结构"""
    mcp_servers: List[ListMCPServerItem] = Field(default_factory=list)  # MCP服务列表


class ListA2AServerResponse(BaseModel):
    """获取A2A服务列表响应结构"""
    a2a_servers: List[ListA2AServerItem] = Field(default_factory=list)  # A2A服务列表
