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

"""检索策略工厂: 根据知识库配置创建对应的检索策略

设计要点:
- 通过 SearchContext 封装检索所需的所有外部依赖(仓储/UOW/嵌入服务),
  策略实现只依赖 SearchContext, 不直接依赖基础设施。
- 工厂函数根据 retrieval_mode 字符串路由到具体策略。
"""
from typing import Callable, List, Optional, Protocol

from app.domain.knowledge.models.knowledge import KnowledgeSearchHit


def merge_extra_tokens(
        tokens: List[str],
        extra_tokens: Optional[List[str]],
) -> List[str]:
    """并入L1查询扩展token(去重, 原查询token在前优先)

    Args:
        tokens: 查询分词结果
        extra_tokens: 上层传入的扩展token(空=不扩展)

    Returns:
        合并后的token列表(顺序稳定, 便于OR串复现)
    """
    if not extra_tokens:
        return tokens
    seen = set(tokens)
    merged = list(tokens)
    for token in extra_tokens:
        if token and token not in seen:
            seen.add(token)
            merged.append(token)
    return merged


class SearchContext:
    """检索上下文: 封装策略执行所需的外部依赖"""

    def __init__(
            self,
            search_chunks_fn: Callable,
            embed_fn: Optional[Callable] = None,
    ) -> None:
        """
        Args:
            search_chunks_fn: FTS检索回调(search_chunks仓储方法签名)
            embed_fn: 向量嵌入回调(text -> List[float], None=不可用)
        """
        self.search_chunks = search_chunks_fn
        self.embed = embed_fn


class SearchStrategy(Protocol):
    """检索策略协议: 所有检索策略实现此接口"""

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
        """执行检索

        Args:
            ctx: 检索上下文(外部依赖)
            kb_id: 知识库id
            kb_name: 知识库名称
            query: 查询文本
            top_k: 返回条数上限
            similarity_threshold: 相似度阈值(0=不启用)
            extra_tokens: L1查询扩展token(并入FTS OR串, 向量策略忽略)

        Returns:
            命中分块列表
        """
        ...


def create_search_strategy(mode: str) -> SearchStrategy:
    """根据检索模式创建策略实例

    Args:
        mode: 检索模式 keyword/vector/hybrid/fulltext

    Returns:
        对应策略实例(未知模式回退keyword)

    Raises:
        ValueError: 不会抛出, 未知模式静默回退keyword
    """
    if mode == "vector":
        from app.domain.knowledge.retrieval.vector_strategy import VectorSearchStrategy
        return VectorSearchStrategy()
    elif mode == "hybrid":
        from app.domain.knowledge.retrieval.hybrid_strategy import HybridSearchStrategy
        return HybridSearchStrategy()
    elif mode == "fulltext":
        from app.domain.knowledge.retrieval.fulltext_strategy import FulltextSearchStrategy
        return FulltextSearchStrategy()
    else:
        from app.domain.knowledge.retrieval.keyword_strategy import KeywordSearchStrategy
        return KeywordSearchStrategy()