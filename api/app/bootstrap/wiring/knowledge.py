#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""知识库域服务装配（含可选向量检索）。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging

from app.application.knowledge.service import KnowledgeService
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)


def get_knowledge_service() -> KnowledgeService:
    """获取知识库服务(库/文档/分块生命周期 + 可配置检索, 仅操作当前登录用户自身数据)"""
    from app.infrastructure.external.llm.embeddings import EmbeddingService

    embed_service = None
    # 环境变量控制是否启用向量检索
    import os
    embed_provider = os.environ.get("EMBEDDING_PROVIDER", "").strip()
    if embed_provider:
        embed_service = EmbeddingService(
            provider=embed_provider,
            ollama_base_url=os.environ.get(
                "EMBEDDING_OLLAMA_BASE_URL", "http://ollama:11434",
            ),
            default_model=os.environ.get("EMBEDDING_OLLAMA_MODEL", "bge-m3"),
            default_dim=int(os.environ.get("EMBEDDING_DIM", "768")),
        )
    return KnowledgeService(uow_factory=get_uow, embed_service=embed_service)
