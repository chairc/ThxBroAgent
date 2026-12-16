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

"""向量语义检索策略: 使用pgvector + 嵌入模型做语义检索

流程:
1. 将查询文本通过嵌入模型转为向量
2. 在pgvector中做余弦相似度搜索(ORDER BY embedding <=> query_vector)
3. 按相似度降序返回top_k条

注意: 向量检索完全通过仓储层SQL执行, 嵌入服务由SearchContext提供。
"""
import logging
from typing import List, Optional

from app.domain.knowledge.models.knowledge import KnowledgeSearchHit
from app.domain.knowledge.retrieval.factory import SearchContext, SearchStrategy

logger = logging.getLogger(__name__)


class VectorSearchStrategy(SearchStrategy):
    """向量语义检索策略"""

    async def search(
            self,
            ctx: SearchContext,
            kb_id: str,
            kb_name: str,
            query: str,
            top_k: int,
            similarity_threshold: float = 0.0,
            extra_tokens: Optional[List[str]] = None,
    ) -> List[KnowledgeSearchHit]:
        """使用向量余弦相似度检索

        extra_tokens为FTS词法扩展, 语义检索无对应概念, 此处忽略。

        Args:
            ctx: 上下文对象
            kb_id: 知识库 ID
            kb_name: 知识库名称
            query: 查询文本
            top_k: 返回数量上限
            similarity_threshold: 相似度阈值
            extra_tokens: 额外令牌数
        """
        if not ctx.embed:
            logger.warning(f"Vector retrieval unavailable (embed_fn not injected), knowledge base[{kb_id}] falling back to empty result")
            return []

        # 1. 将查询文本转为向量
        query_vector = await ctx.embed(query)
        if not query_vector:
            logger.warning(f"Embedding query failed (query={query[:50]}), returning empty result")
            return []

        # 2. 通过上下文提供的搜索方法(仓储层负责执行向量检索SQL)
        # 这里借用 search_chunks 的 query_tsquery 参数来传向量序列化
        # 更优雅的方式是改造仓储接口, 但为MVP快速实现, 用约定方式传递
        vector_str = "[" + ",".join(f"{v:.8f}" for v in query_vector) + "]"

        hits = await ctx.search_chunks(
            kb_ids=[kb_id],
            query_tsquery=f"__VECTOR__:{vector_str}",
            top_k=top_k,
        )

        # 3. 阈值过滤
        if similarity_threshold > 0:
            hits = [h for h in hits if h.rank >= similarity_threshold]

        for hit in hits:
            hit.kb_name = kb_name

        return hits