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

"""跨会话召回端口

召回工具（`SessionRecallTool`）只依赖本协议，命中项以结构化视图暴露，
避免引用应用层定义的返回值类型。
"""
from datetime import datetime
from typing import Optional, Protocol, Sequence


class SessionRecallHitView(Protocol):
    """召回命中项的结构化视图"""

    session_id: str
    title: str
    role: str
    message: str
    created_at: Optional[datetime]
    rank: float


class SessionRecaller(Protocol):
    """跨会话全文召回能力"""

    async def recall(
            self,
            user_id: str,
            query: str,
            top_k: int = 5,
            exclude_session_id: Optional[str] = None,
            extra_tokens: Optional[list[str]] = None,
            fetch_k: Optional[int] = None,
            current_session_id: Optional[str] = None,
            include_current: bool = False,
    ) -> Sequence[SessionRecallHitView]:
        """按关键词召回用户历史会话消息

        Args:
            user_id: 会话属主
            query: 检索词
            top_k: 返回条数
            exclude_session_id: 需要排除的会话 ID
            extra_tokens: 查询扩展 token
            fetch_k: 宽召回内部检索条数
            current_session_id: 当前会话 ID（其所属分支家族整体隔离）
            include_current: 是否允许当前会话自身进入结果（家族其他会话仍隔离）

        Returns:
            按相关度降序排列的命中列表
        """
        ...
