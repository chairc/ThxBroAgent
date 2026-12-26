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

"""知识库域服务装配（含可选向量检索）。

组合根（bootstrap）职责：只负责对象构造与生命周期编排，不含业务规则。
迁移自 app/interfaces/service_dependencies.py（202611-api-business-layout T2）。
"""
import logging

from app.application.drive.service import DriveService
from app.application.knowledge.service import KnowledgeService
from app.core.config import (
    DEFAULT_EMBEDDING_DIM,
    DEFAULT_EMBEDDING_OLLAMA_BASE_URL,
    DEFAULT_EMBEDDING_OLLAMA_MODEL,
)
from app.core.features import is_library_enabled
from app.infrastructure.external.file_storage.factory import get_file_storage
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)


def _build_quota_service() -> DriveService | None:
    """资料库启用时构建云空间配额服务(关闭时零依赖注入)"""
    if not is_library_enabled():
        return None
    try:
        return DriveService(uow_factory=get_uow, file_storage=get_file_storage())
    except Exception as e:
        logger.warning(f"Drive quota service assembly failed (knowledge quota disabled): {e}")
        return None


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
                "EMBEDDING_OLLAMA_BASE_URL", DEFAULT_EMBEDDING_OLLAMA_BASE_URL,
            ),
            default_model=os.environ.get(
                "EMBEDDING_OLLAMA_MODEL", DEFAULT_EMBEDDING_OLLAMA_MODEL,
            ),
            default_dim=int(os.environ.get("EMBEDDING_DIM", str(DEFAULT_EMBEDDING_DIM))),
        )
    return KnowledgeService(
        uow_factory=get_uow,
        embed_service=embed_service,
        quota_service=_build_quota_service(),
    )
