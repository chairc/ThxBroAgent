#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""检索策略模块: 可配置的召回策略工厂

设计要点(策略模式):
- keyword: FTS关键词检索(兼容既有CJK bigram分词)
- vector: 向量语义检索(pgvector + Ollama embedding)
- hybrid: FTS + 向量混合 + RRF融合排序
- fulltext: 纯PG FTS(不加CJK bigram分词, 依赖PG自带parser)

每个策略实现统一的 search 接口, 知识库服务根据 retrieval_mode 按需创建。
"""
from app.domain.knowledge.retrieval.keyword_strategy import KeywordSearchStrategy
from app.domain.knowledge.retrieval.vector_strategy import VectorSearchStrategy
from app.domain.knowledge.retrieval.hybrid_strategy import HybridSearchStrategy
from app.domain.knowledge.retrieval.fulltext_strategy import FulltextSearchStrategy
from app.domain.knowledge.retrieval.factory import create_search_strategy, SearchStrategy, SearchContext

__all__ = [
    "SearchStrategy",
    "SearchContext",
    "KeywordSearchStrategy",
    "VectorSearchStrategy",
    "HybridSearchStrategy",
    "FulltextSearchStrategy",
    "create_search_strategy",
]