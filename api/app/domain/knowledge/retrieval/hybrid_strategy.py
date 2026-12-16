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

"""混合检索策略: FTS关键词 + 向量语义 + RRF融合排序

流程:
1. 并行执行 FTS 关键词检索 和 向量语义检索
2. 使用 RRF(Reciprocal Rank Fusion) 融合两路结果
3. 按 RRF score 降序返回 top_k 条

RRF公式: score(d) = Σ(1 / (k + rank_i(d)))
其中 k 为 RRF 常数(默认60), rank_i(d) 为文档d在第i路检索中的排名。
"""
import logging
from typing import List, Optional

from app.domain.knowledge.models.knowledge import KnowledgeSearchHit
from app.domain.knowledge.text.cjk_tokenizer import join_tokens, tokenize
from app.domain.knowledge.retrieval.factory import SearchContext, SearchStrategy, merge_extra_tokens

logger = logging.getLogger(__name__)

# RRF 常数(防止分母过小, 平衡两路)
_RRF_K = 60.0


def _rrf_rank(hits_list: List[List[KnowledgeSearchHit]], top_k: int) -> List[KnowledgeSearchHit]:
    """RRF融合: 多路结果合并排序"""
    scores: dict[str, float] = {}
    hit_map: dict[str, KnowledgeSearchHit] = {}
    seen_keys: set[str] = set()

    for hits in hits_list:
        for rank, hit in enumerate(hits, start=1):
            key = f"{hit.kb_id}:{hit.document_id}:{hit.seq}"
            if key not in seen_keys:
                seen_keys.add(key)
                hit_map[key] = hit
                scores[key] = 0.0
            scores[key] += 1.0 / (_RRF_K + rank)

    sorted_keys = sorted(scores.keys(), key=lambda k: scores[k], reverse=True)
    result = []
    for key in sorted_keys[:top_k]:
        hit = hit_map[key]
        hit.rank = scores[key]  # RRF score 作为 rank
        result.append(hit)
    return result


class HybridSearchStrategy(SearchStrategy):
    """混合检索策略(FTS + 向量 + RRF)"""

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
        """并行执行 FTS 和向量检索, RRF 融合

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

        # 宽召回: 每路检索 top_k * 3, RRF 后截取 top_k
        fetch_k = max(top_k * 3, 10)

        # 1. FTS 关键词检索(并入L1查询扩展token)
        tokens = merge_extra_tokens(tokenize(query), extra_tokens)
        fts_hits: List[KnowledgeSearchHit] = []
        if tokens:
            query_tsquery = join_tokens(tokens, separator=" | ")
            fts_hits = await ctx.search_chunks(
                kb_ids=[kb_id],
                query_tsquery=query_tsquery,
                top_k=fetch_k,
            )

        # 2. 向量检索
        vec_hits: List[KnowledgeSearchHit] = []
        if ctx.embed:
            try:
                query_vector = await ctx.embed(query)
                if query_vector:
                    vector_str = "[" + ",".join(f"{v:.8f}" for v in query_vector) + "]"
                    vec_hits = await ctx.search_chunks(
                        kb_ids=[kb_id],
                        query_tsquery=f"__VECTOR__:{vector_str}",
                        top_k=fetch_k,
                    )
                    if similarity_threshold > 0:
                        vec_hits = [h for h in vec_hits if h.rank >= similarity_threshold]
            except Exception as e:
                logger.warning(f"Hybrid retrieval: vector retrieval failed (degraded to FTS only): {e}")

        # 3. RRF 融合
        all_hits = [fts_hits, vec_hits]
        merged = _rrf_rank(all_hits, top_k)

        for hit in merged:
            hit.kb_name = kb_name

        return merged