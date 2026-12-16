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

"""项目请求/响应Schema

风格对齐 interfaces/schemas/automation.py, 全部使用Pydantic BaseModel。
"""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class ProjectCreateRequest(BaseModel):
    """创建项目请求"""
    name: str = Field(..., max_length=50, description="项目名称")
    description: str = Field(default="", max_length=500, description="项目描述")


class ProjectRenameRequest(BaseModel):
    """重命名项目请求"""
    name: str = Field(..., max_length=50, description="项目名称")


class ProjectItem(BaseModel):
    """项目列表条目"""
    project_id: str
    name: str
    description: str = ""
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ListProjectResponse(BaseModel):
    """项目列表响应"""
    projects: List[ProjectItem]


class CreateProjectResponse(BaseModel):
    """创建项目响应(返回项目id)"""
    project_id: str


class AssignSessionRequest(BaseModel):
    """会话归属调整请求

    project_id为None表示把会话移出当前项目(回到未分组)。
    """
    session_id: str = Field(..., description="会话id")
    project_id: Optional[str] = Field(default=None, description="目标项目id(None=移出项目)")
