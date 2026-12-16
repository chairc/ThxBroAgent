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

"""关键词检索策略(FTS): 兼容既有CJK bigram分词实现

和当前实现完全一致——使用 CJK tokenize + to_tsvector/to_tsquery 做 FTS 检索。
"""
import logging
from typing import List, Optional

from app.domain.knowledge.models.knowledge import KnowledgeSearchHit
from app.domain.knowledge.text.cjk_tokenizer import join_tokens, tokenize
from app.domain.knowledge.retrieval.factory import SearchContext, SearchStrategy, merge_extra_tokens

logger = logging.getLogger(__name__)


class KeywordSearchStrategy(SearchStrategy):
    """关键词FTS检索策略(兼容既有实现)"""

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
        """CJK bigram 分词后 FTS 检索

        Args:
            ctx: 上下文对象
            kb_id: 知识库 ID
            kb_name: 知识库名称
            query: 查询文本
            top_k: 返回数量上限
            similarity_threshold: 相似度阈值
            extra_tokens: 额外令牌数
        """
        tokens = merge_extra_tokens(tokenize(query), extra_tokens)
        if not tokens:
            return []
        query_tsquery = join_tokens(tokens, separator=" | ")

        hits = await ctx.search_chunks(
            kb_ids=[kb_id],
            query_tsquery=query_tsquery,
            top_k=top_k,
        )

        # 命中后补上 kb_name (仓储层仅返回 kb_id)
        for hit in hits:
            hit.kb_name = kb_name

        # 关键词模式不做阈值过滤(rank 0 也可能有值)
        return hits