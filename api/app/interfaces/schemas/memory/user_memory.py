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

"""用户长期记忆请求/响应Schema(L2, 双形态升级方案轨道三M1)

风格对齐 interfaces/schemas/knowledge.py, 全部使用Pydantic BaseModel。
"""
from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

# 类别取值与领域模型 MemoryCategory 保持一致(单一事实源在领域层)
MemoryCategoryLiteral = Literal["preference", "fact", "project"]


class UserMemoryItem(BaseModel):
    """用户记忆条目(我的记忆页)"""
    memory_id: str
    content: str
    category: str = "fact"
    source_session_id: str = ""
    memory_scope: str = "shared"
    project_id: str = ""
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ListUserMemoryResponse(BaseModel):
    """我的记忆列表响应"""
    memories: List[UserMemoryItem] = Field(default_factory=list)
    total: int = 0


class UserMemoryCreateRequest(BaseModel):
    """手动新增记忆请求(管理页入口, 与Agent memory_save同链路)"""
    content: str = Field(..., min_length=1, max_length=500, description="记忆内容(一句话规范化陈述)")
    category: MemoryCategoryLiteral = Field(default="fact", description="类别: preference/fact/project")


class CreateUserMemoryResponse(BaseModel):
    """新增记忆响应(创建后重拉列表获取完整条目)"""
    created: bool = True


class DeleteUserMemoryResponse(BaseModel):
    """删除记忆响应(软删)"""
    memory_id: str
    deleted: bool = True
