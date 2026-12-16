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

"""检索语义化共用管道(C3): L1查询扩展 → L2宽召回 → L3 LLM重排

三线检索工具(知识库/记忆/会话召回)统一接入: fetch回调封装各线service
检索(服务端已做属主过滤与条数钳制), 本管道负责扩展词计算/宽召回预算/
重排降级, 任一环节异常不阻断(增强不阻断红线)。
"""
from typing import Any, Awaitable, Callable, Dict, List, Optional

from app.domain.agents.retrieval.llm_rerank import LLMReranker
from app.domain.agents.retrieval.query_expansion import expand_query_terms

# C3宽召回倍数: rerank开启时内部检索top_k×倍数(服务端上限30钳制)
DEFAULT_FETCH_MULTIPLIER = 4

# fetch回调: (extra_tokens, fetch_k) -> 候选列表
FetchCall = Callable[[Optional[List[str]], Optional[int]], Awaitable[List[Any]]]


async def rerankable_search(
        query: str,
        top_k: int,
        fetch: FetchCall,
        text_getter: Callable[[Any], str],
        reranker: Optional[LLMReranker] = None,
        expansion_groups: Optional[Dict[str, List[str]]] = None,
        fetch_multiplier: int = DEFAULT_FETCH_MULTIPLIER,
) -> List[Any]:
    """C3检索管道: L1扩展→L2宽召回→L3重排, 截取top_k

    Args:
        query: 原始检索查询
        top_k: 最终返回条数
        fetch: 各线service检索回调(封装extra_tokens/fetch_k透传)
        text_getter: 从候选取重排文本(各线命中结构字段不同)
        reranker: LLM轻量重排器(None时仅L1+截断, 行为对齐既有+扩展词)
        expansion_groups: 管理员追加同义词组(None=仅内置词典)
        fetch_multiplier: 宽召回倍数(rerank关闭时不放大)

    Returns:
        最终命中列表(重排失败自动降级原序)
    """
    extra_tokens = expand_query_terms(query, expansion_groups) or None
    fetch_k = top_k * fetch_multiplier if reranker is not None else None
    hits = await fetch(extra_tokens, fetch_k)
    if reranker is not None and len(hits) > 1:
        return await reranker.rerank(query, hits, top_k, text_getter)
    return hits[:top_k]
