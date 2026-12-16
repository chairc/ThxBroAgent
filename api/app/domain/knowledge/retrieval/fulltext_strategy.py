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

"""纯PG FTS检索策略: 不使用CJK bigram分词, 依赖PG自带的parser

适合英文内容为主的知识库, 或不需要中文分词的场景。
查询文本直接传给 to_tsquery('simple', plainto_tsquery风格),
不对中文做额外处理。
"""
import logging
from typing import List, Optional

from app.domain.knowledge.models.knowledge import KnowledgeSearchHit
from app.domain.knowledge.retrieval.factory import SearchContext, SearchStrategy, merge_extra_tokens

logger = logging.getLogger(__name__)


class FulltextSearchStrategy(SearchStrategy):
    """纯PG FTS检索策略(不使用CJK bigram分词)"""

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
        """直接以 plainto_tsquery 查询, 不做额外分词

        Args:
            ctx: 上下文对象
            kb_id: 知识库 ID
            kb_name: 知识库名称
            query: 查询文本
            top_k: 返回数量上限
            similarity_threshold: 相似度阈值
            extra_tokens: 额外令牌数
        """
        if not query or not query.strip():
            return []

        # 使用 plainto_tsquery (PG自带parser, 会处理英文词干/中文单字)
        # 这里仍走 ctx.search_chunks 但 query_tsquery 不强制 CJK 分词
        # 由于仓储层的 search_chunks 接收的是已经拼好的 tsquery 字符串,
        # 这里直接传入原始查询的 plainto_tsquery 等价物
        # 为了让仓储层复用, 这里传一个简化查询串
        simplified = query.strip().replace(" ", " & ")
        # L1扩展token以OR并入(与本模式"短语与"语义叠加, 只扩召回不缩范围)
        merged_tokens = merge_extra_tokens([], extra_tokens)
        if merged_tokens:
            simplified = " | ".join([simplified, *merged_tokens])
        if len(simplified) > 500:
            simplified = simplified[:500]

        hits = await ctx.search_chunks(
            kb_ids=[kb_id],
            query_tsquery=simplified,
            top_k=top_k,
        )

        for hit in hits:
            hit.kb_name = kb_name

        return hits