#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Q5例程请求/响应Schema(风格对齐 interfaces/schemas/automation.py)"""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class RoutineSlotSchema(BaseModel):
    """例程参数槽位"""
    name: str = Field(..., max_length=50, description="槽位名(与模板{{占位符}}同名)")
    description: str = Field(default="", max_length=200, description="槽位语义")
    default_value: str = Field(default="", max_length=200, description="缺省值(可选)")


class RoutineCreateFromSessionRequest(BaseModel):
    """从既有会话蒸馏创建例程请求"""
    session_id: str = Field(..., max_length=64, description="来源会话ID(须为本人会话)")
    name: str = Field(..., max_length=50, description="例程名称")


class RoutineUpdateRequest(BaseModel):
    """更新例程请求(全字段可选)"""
    name: Optional[str] = Field(default=None, max_length=50)
    description: Optional[str] = Field(default=None, max_length=200)
    template: Optional[str] = None
    slots: Optional[List[RoutineSlotSchema]] = None
    enabled: Optional[bool] = None


class RoutineItem(BaseModel):
    """例程列表条目"""
    routine_id: str
    name: str
    description: str = ""
    template: str
    slots: List[RoutineSlotSchema] = Field(default_factory=list)
    steps_digest: str = ""
    source_session_id: Optional[str] = None
    enabled: bool = True
    version: int = 1
    task_binding_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ListRoutineResponse(BaseModel):
    """例程列表响应"""
    routines: List[RoutineItem]


class CreateRoutineResponse(BaseModel):
    """创建例程响应"""
    routine_id: str
