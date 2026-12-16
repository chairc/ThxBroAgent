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

"""知识库仓储协议定义

风格对齐 domain/repositories/project_repository.py, 采用 Protocol 定义接口。
"""
from typing import List, Optional, Protocol

from app.domain.knowledge.models.knowledge import (
    KnowledgeBase,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSearchHit,
)


class KnowledgeRepository(Protocol):
    """知识库仓储协议"""

    # ==================== 知识库 ====================

    async def save_knowledge_base(self, kb: KnowledgeBase) -> None:
        """保存知识库

        Args:
            kb: 参数
        """
        ...

    async def get_knowledge_base_by_id(self, kb_id: str) -> Optional[KnowledgeBase]:
        """按 ID 查询知识库

        Args:
            kb_id: 知识库 ID
        """
        ...

    async def list_knowledge_bases_by_user(
            self, user_id: str, enabled_only: bool = False,
    ) -> List[KnowledgeBase]:
        """列出用户的知识库

        Args:
            user_id: 用户 ID
            enabled_only: 参数
        """
        ...

    async def count_enabled_knowledge_bases(self, user_id: str) -> int:
        """统计启用的知识库数

        Args:
            user_id: 用户 ID
        """
        ...

    async def delete_knowledge_base(self, kb_id: str) -> None:
        """删除知识库

        Args:
            kb_id: 知识库 ID
        """
        ...

    # ==================== 文档 ====================

    async def save_document(self, doc: KnowledgeDocument) -> None:
        """保存知识库文档

        Args:
            doc: 参数
        """
        ...

    async def get_document_by_id(self, doc_id: str) -> Optional[KnowledgeDocument]:
        """按 ID 查询知识库文档

        Args:
            doc_id: 参数
        """
        ...

    async def update_document_chunk_count(self, doc_id: str, chunk_count: int) -> None:
        """更新文档分块计数

        Args:
            doc_id: 参数
            chunk_count: 参数
        """
        ...

    async def list_documents_by_kb(self, kb_id: str) -> List[KnowledgeDocument]:
        """列出知识库文档

        Args:
            kb_id: 知识库 ID
        """
        ...

    async def delete_document(self, doc_id: str) -> None:
        """删除知识库文档

        Args:
            doc_id: 参数
        """
        ...

    # ==================== 分块与检索 ====================

    async def save_chunks(self, chunks: List[KnowledgeChunk]) -> None:
        """批量保存文档分块

        Args:
            chunks: 参数
        """
        ...

    async def save_chunk(self, chunk: KnowledgeChunk) -> None:
        """保存文档分块

        Args:
            chunk: 参数
        """
        ...

    async def update_parent_snapshot(self, document_id: str, previous: str, current: str) -> None:
        """同步同一文档内仍引用旧父块的子块"""
        ...

    async def get_chunk_by_id(self, chunk_id: str) -> Optional[KnowledgeChunk]:
        """按 ID 查询文档分块

        Args:
            chunk_id: 分块 ID
        """
        ...

    async def list_chunks_by_document(
            self, document_id: str, offset: int = 0, limit: Optional[int] = None,
    ) -> List[KnowledgeChunk]:
        """查询文档的分块列表

        Args:
            document_id: 文档 ID
            offset: 偏移量
            limit: 返回数量上限
        """
        ...

    async def update_chunk_vector(self, chunk_id: str, vector_text: str) -> None:
        """更新分块向量

        Args:
            chunk_id: 分块 ID
            vector_text: 参数
        """
        ...

    async def clear_chunk_vector(self, chunk_id: str) -> None:
        """清空分块向量

        Args:
            chunk_id: 分块 ID
        """
        ...

    async def delete_chunk(self, chunk_id: str) -> None:
        """删除文档分块

        Args:
            chunk_id: 分块 ID
        """
        ...

    async def count_chunks_by_document(self, document_id: str) -> int:
        """统计文档的分块数

        Args:
            document_id: 文档 ID
        """
        ...

    async def sum_document_bytes(self, user_id: str) -> int:
        """统计用户知识库文档原文的 UTF-8 字节数(云空间配额用)

        Args:
            user_id: 用户 ID
        """
        ...

    async def sum_kb_document_bytes(self, kb_id: str) -> int:
        """统计单个知识库文档原文的 UTF-8 字节数(删除知识库扣减配额用)

        Args:
            kb_id: 知识库 ID
        """
        ...

    async def max_chunk_seq(self, document_id: str) -> int:
        """查询文档最大分块序号

        Args:
            document_id: 文档 ID
        """
        ...

    async def search_chunks(
            self,
            kb_ids: List[str],
            query_tsquery: str,
            top_k: int,
    ) -> List[KnowledgeSearchHit]:
        """检索文档分块

        Args:
            kb_ids: 参数
            query_tsquery: 参数
            top_k: 参数
        """
        ...
