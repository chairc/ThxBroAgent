#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""管理端配置 DTO。

定义配置列表、派生模型与更新请求的响应结构。
"""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.domain.app_config.models.app_config import (
    LLMConfig,
    ListA2AServerItem,
    ListMCPServerItem,
)


class ListMCPServerResponse(BaseModel):
    """获取MCP服务列表响应结构"""
    mcp_servers: List[ListMCPServerItem] = Field(default_factory=list)  # MCP服务列表


class ListA2AServerResponse(BaseModel):
    """获取A2A服务列表响应结构"""
    a2a_servers: List[ListA2AServerItem] = Field(default_factory=list)  # A2A服务列表


class DerivedLLMConfigsResponse(BaseModel):
    """派生LLM配置(规划/视觉兜底/轻量快档)响应结构,None表示未配置(回退主LLM)"""
    planner: Optional[LLMConfig] = None  # 规划专用LLM配置
    multimodal: Optional[LLMConfig] = None  # 视觉兜底专用LLM配置
    fast: Optional[LLMConfig] = None  # 轻量任务快档LLM配置(E1快慢分级)


class DerivedLLMConfigUpdateRequest(BaseModel):
    """派生LLM配置更新请求"""
    kind: Literal["planner", "multimodal", "fast"]  # 配置类型
    config: Optional[LLMConfig] = None  # None表示清除该配置(回退主LLM/自动派生)
