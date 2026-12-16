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

"""知识库检索端口

知识库工具（`KnowledgeTool`）只依赖本协议，不引用应用层服务实现。
"""
from typing import List, Optional, Protocol

from app.domain.knowledge.models.knowledge import KnowledgeBase, KnowledgeSearchResult


class KnowledgeRetriever(Protocol):
    """知识库检索能力"""

    async def get_capability_hint(
            self, user_id: str, kb_ids: Optional[List[str]] = None,
    ) -> Optional[str]:
        """返回知识库能力摘要

        Args:
            user_id: 用户 ID
            kb_ids: 会话挂载的知识库白名单；None 表示全部启用库

        Returns:
            能力摘要文本；无可用库时返回 None
        """
        ...

    async def list_knowledge_bases(self, user_id: str) -> List[KnowledgeBase]:
        """获取用户的知识库列表

        Args:
            user_id: 用户 ID

        Returns:
            知识库列表
        """
        ...

    async def search(
            self,
            user_id: str,
            query: str,
            kb_ids: Optional[List[str]] = None,
            top_k: int = 5,
            extra_tokens: Optional[List[str]] = None,
            fetch_k: Optional[int] = None,
    ) -> KnowledgeSearchResult:
        """跨库检索

        Args:
            user_id: 用户 ID
            query: 检索词
            kb_ids: 检索范围白名单；None 表示全部启用库
            top_k: 返回条数
            extra_tokens: 查询扩展 token
            fetch_k: 宽召回内部检索条数

        Returns:
            检索结果
        """
        ...
