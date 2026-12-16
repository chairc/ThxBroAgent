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

"""知识库应用服务: 库/文档/分块生命周期 + FTS检索

分层约定(对齐 project_service.py):
- 路由层仅做参数/权限编排, 业务规则(归属校验/预算/分块)在本服务内实现
- 所有写操作通过 uow_factory 创建独立工作单元
- 检索范围恒以 user_id 属主 + enabled + status=ready 过滤(隔离红线)
"""
import base64
import binascii
import logging
from typing import Any, Callable, List, Optional, Tuple

from app.application.errors.exceptions import BadRequestError, NotFoundError
from app.domain.knowledge.models.knowledge import (
    KnowledgeBase,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSearchHit,
    KnowledgeSearchResult,
)
from app.domain.ports.runtime.providers import create_embedding_service
from app.domain.ports.storage.quota import StorageQuotaPort
from app.domain.ports.storage.uow import IUnitOfWork
from app.domain.knowledge.parsing.binary_extractors import (
    MAX_RAW_BYTES,
    extract_text,
    is_binary_extractable,
)
from app.domain.knowledge.parsing.chunker import (
    chunk_general,
    chunk_parent_child,
    preprocess_text,
)
from app.domain.knowledge.text.keywords import extract_keywords
from app.domain.knowledge.retrieval.factory import (
    SearchContext,
    create_search_strategy,
)
from app.core.i18n import localized

logger = logging.getLogger(__name__)

# 导入限制
MAX_CONTENT_CHARS = 2 * 1024 * 1024  # 单文档原文上限(2MB字符,公共常量供schema层复用)
MAX_CHUNK_CHARS = 10000               # 单分块内容上限(人工维护分块护栏, 公共常量供schema层复用)

# 分块列表分页(管理页)
DEFAULT_CHUNK_PAGE_SIZE = 20          # 默认每页条数
MAX_CHUNK_PAGE_SIZE = 200             # 每页条数上限(防单次拉取过大)

# 检索预算
_MAX_TOP_K = 10                       # 单次检索返回条数上限
_MAX_FETCH_K = 30                     # C3宽召回内部检索上限(供LLM重排取候选)
_RESULT_CONTENT_MAX_CHARS = 600       # 返回给Agent的单条分块内容截断(上下文护栏)

# 检索查询串长度护栏(OR拼接后的tsquery串上限, 防超长查询打爆规划器)
_MAX_QUERY_TOKENS = 24


class KnowledgeService:
    """知识库服务"""

    def __init__(
            self,
            uow_factory: Callable[[], IUnitOfWork],
            embed_service: Optional[Any] = None,
            quota_service: Optional[StorageQuotaPort] = None,
    ) -> None:
        """构造函数，完成知识库服务初始化

        Args:
            uow_factory: 工作单元工厂
            embed_service: 嵌入服务(None=向量检索不可用, 回退keyword/fulltext)
            quota_service: 云空间配额服务(None=不计入资料库配额)
        """
        self._uow_factory = uow_factory
        self._embed_service = embed_service
        self._quota_service = quota_service

    # ==================== 知识库 ====================

    async def create_knowledge_base(
            self, user_id: str, name: str, description: str = "",
            *,
            icon: str = "",
            chunk_mode: str = "general",
            parent_child_mode: str = "paragraph",
            chunk_delimiter: str = "\n",
            preprocessing_rules: Optional[List[str]] = None,
            chunk_size: int = 1024,
            chunk_overlap: int = 50,
            index_method: str = "high_quality",
            retrieval_mode: str = "hybrid",
            embedding_base_url: str = "",
            embedding_model: str = "",
            embedding_dim: int = 768,
            similarity_threshold: float = 0.5,
            top_k: int = 3,
            rerank_model: str = "",
    ) -> KnowledgeBase:
        """创建知识库(含分段/索引/检索配置)

        Args:
            user_id: 用户 ID
            name: 名称
            description: 描述
            icon: icon
            chunk_mode: 分块模式
            parent_child_mode: 父子分块模式
            chunk_delimiter: 分块分隔符
            preprocessing_rules: 预处理规则
            chunk_size: 分块大小
            chunk_overlap: 分块重叠长度
            index_method: 索引方法
            retrieval_mode: 检索模式
            embedding_base_url: 向量服务基础 URL
            embedding_model: 向量模型
            embedding_dim: 向量维度
            similarity_threshold: 相似度阈值
            top_k: 返回数量上限
            rerank_model: 重排模型
        """
        if not name or not name.strip():
            raise BadRequestError("Knowledge base name cannot be empty")
        normalized_chunk_mode = self._normalize_chunk_mode(chunk_mode)
        kb = KnowledgeBase(
            user_id=user_id,
            name=name.strip(),
            description=(description or "").strip(),
            icon=(icon or "").strip()[:64],
            chunk_mode=normalized_chunk_mode,
            parent_child_mode=self._normalize_parent_child_mode(parent_child_mode),
            chunk_delimiter=chunk_delimiter if chunk_delimiter is not None else "\n",
            preprocessing_rules=list(preprocessing_rules or []),
            chunk_size=int(chunk_size),
            chunk_overlap=int(chunk_overlap),
            index_method=self._normalize_index_method(index_method, normalized_chunk_mode),
            retrieval_mode="",
            embedding_base_url=(embedding_base_url or "").strip(),
            embedding_model=embedding_model,
            embedding_dim=embedding_dim,
            similarity_threshold=similarity_threshold,
            top_k=top_k,
            rerank_model=rerank_model,
        )
        kb.retrieval_mode = self._normalize_retrieval_mode(
            kb.index_method, retrieval_mode,
            embedding_available=bool(kb.embedding_base_url) or self._embed_service is not None,
        )
        async with self._uow_factory() as uow:
            await uow.knowledge.save_knowledge_base(kb)
        logger.info(
            f"user[{user_id}] knowledge base created: {kb.id} "
            f"[chunking={kb.chunk_mode}/{kb.parent_child_mode}, index={kb.index_method}, "
            f"retrieval={kb.retrieval_mode}]"
        )
        return kb

    async def list_knowledge_bases(self, user_id: str) -> List[KnowledgeBase]:
        """获取当前用户的知识库列表

        Args:
            user_id: 用户 ID
        """
        async with self._uow_factory() as uow:
            return await uow.knowledge.list_knowledge_bases_by_user(user_id)

    async def update_knowledge_base(
            self, user_id: str, kb_id: str,
            name: Optional[str] = None,
            description: Optional[str] = None,
            icon: Optional[str] = None,
            enabled: Optional[bool] = None,
            chunk_mode: Optional[str] = None,
            parent_child_mode: Optional[str] = None,
            chunk_delimiter: Optional[str] = None,
            preprocessing_rules: Optional[List[str]] = None,
            chunk_size: Optional[int] = None,
            chunk_overlap: Optional[int] = None,
            index_method: Optional[str] = None,
            retrieval_mode: Optional[str] = None,
            embedding_base_url: Optional[str] = None,
            embedding_model: Optional[str] = None,
            embedding_dim: Optional[int] = None,
            similarity_threshold: Optional[float] = None,
            top_k: Optional[int] = None,
            rerank_model: Optional[str] = None,
    ) -> KnowledgeBase:
        """更新知识库(名称/描述/图标/启停/分段/索引/检索配置, 仅更新显式传入字段)

        Args:
            user_id: 用户 ID
            kb_id: 知识库 ID
            name: 名称
            description: 描述
            icon: icon
            enabled: 是否启用
            chunk_mode: 分块模式
            parent_child_mode: 父子分块模式
            chunk_delimiter: 分块分隔符
            preprocessing_rules: 预处理规则
            chunk_size: 分块大小
            chunk_overlap: 分块重叠长度
            index_method: 索引方法
            retrieval_mode: 检索模式
            embedding_base_url: 向量服务基础 URL
            embedding_model: 向量模型
            embedding_dim: 向量维度
            similarity_threshold: 相似度阈值
            top_k: 返回数量上限
            rerank_model: 重排模型
        """
        kb = await self._get_owned_kb(user_id, kb_id)
        if name is not None:
            if not name.strip():
                raise BadRequestError("Knowledge base name cannot be empty")
            kb.name = name.strip()
        if description is not None:
            kb.description = description.strip()
        if icon is not None:
            kb.icon = icon.strip()[:64]
        if enabled is not None:
            kb.enabled = enabled
        if chunk_mode is not None:
            kb.chunk_mode = self._normalize_chunk_mode(chunk_mode)
        if parent_child_mode is not None:
            kb.parent_child_mode = self._normalize_parent_child_mode(parent_child_mode)
        if chunk_delimiter is not None:
            kb.chunk_delimiter = chunk_delimiter
        if preprocessing_rules is not None:
            kb.preprocessing_rules = list(preprocessing_rules)
        if chunk_size is not None:
            kb.chunk_size = int(chunk_size)
        if chunk_overlap is not None:
            kb.chunk_overlap = int(chunk_overlap)
        if index_method is not None:
            kb.index_method = self._normalize_index_method(index_method, kb.chunk_mode)
        if embedding_base_url is not None:
            kb.embedding_base_url = embedding_base_url.strip()
        if embedding_model is not None:
            kb.embedding_model = embedding_model
        if embedding_dim is not None:
            kb.embedding_dim = embedding_dim
        if similarity_threshold is not None:
            kb.similarity_threshold = similarity_threshold
        if top_k is not None:
            kb.top_k = top_k
        if rerank_model is not None:
            kb.rerank_model = rerank_model
        # 索引方式或检索方式任一变更后统一归一化(经济模式强制关键词检索)
        kb.retrieval_mode = self._normalize_retrieval_mode(
            kb.index_method, retrieval_mode if retrieval_mode is not None else kb.retrieval_mode,
            embedding_available=bool(kb.embedding_base_url) or self._embed_service is not None,
        )
        async with self._uow_factory() as uow:
            await uow.knowledge.save_knowledge_base(kb)
        return kb

    async def delete_knowledge_base(self, user_id: str, kb_id: str) -> None:
        """删除知识库(级联删除文档与分块)

        Args:
            user_id: 用户 ID
            kb_id: 知识库 ID
        """
        await self._get_owned_kb(user_id, kb_id)
        async with self._uow_factory() as uow:
            kb_bytes = await uow.knowledge.sum_kb_document_bytes(kb_id)
            await uow.knowledge.delete_knowledge_base(kb_id)
        if self._quota_service is not None and kb_bytes > 0:
            await self._quota_service.add_usage(user_id, -kb_bytes)
        logger.info(f"user[{user_id}] deleted knowledge base[{kb_id}]")

    # ==================== 文档 ====================

    async def add_document(
            self,
            user_id: str,
            kb_id: str,
            filename: str,
            content: str,
            encoding: str = "text",
    ) -> KnowledgeDocument:
        """导入文档: 归属校验 → (二进制)抽取 → 分块 → 文档+分块落库(单事务)

        Args:
            user_id: 当前用户id
            kb_id: 目标知识库id
            filename: 文档名(含扩展名)
            content: 文档内容(encoding=text为纯文本; base64为二进制文件编码)
            encoding: 内容编码(text/base64), base64时按扩展名服务端抽取文本

        Raises:
            NotFoundError/BadRequestError: 库不存在/无权操作/内容非法/抽取失败
        """
        kb = await self._get_owned_kb(user_id, kb_id)

        # 1.二进制通道: base64解码 → 按扩展名抽取纯文本(PDF/DOCX/XLSX/PPTX)
        if encoding == "base64":
            content = self._extract_binary_content(filename, content)
        elif encoding != "text":
            raise BadRequestError(localized("Unsupported content encoding: {encoding}", encoding=encoding))

        # 2.文本预处理(替换连续空白/删除URL与邮箱)
        content = preprocess_text(content, kb.preprocessing_rules)
        if not content or not content.strip():
            raise BadRequestError("Document content cannot be empty")
        if len(content) > MAX_CONTENT_CHARS:
            raise BadRequestError(
                localized("Document content exceeds the limit ({len}/{MAX_CONTENT_CHARS} characters), please split it before importing", len=len(content), MAX_CONTENT_CHARS=MAX_CONTENT_CHARS)
            )
        content_bytes = len(content.encode("utf-8"))
        if self._quota_service is not None:
            await self._quota_service.ensure_capacity(user_id, content_bytes)

        # 3.按知识库配置分段(通用 / 父子分段)
        pieces = self._build_pieces(kb, content)
        if not pieces:
            raise BadRequestError("The document has no usable content and cannot be indexed")
        doc = KnowledgeDocument(
            kb_id=kb_id,
            filename=filename.strip() or "未命名文档",
            content=content,
            char_count=len(content),
            chunk_count=len(pieces),
        )

        # 4.索引方式: 经济模式提关键词 / 高质量模式生成向量
        keywords_list, embeddings = await self._build_index_assets(kb, pieces)
        chunks = [
            KnowledgeChunk(
                document_id=doc.id,
                kb_id=kb_id,
                seq=seq,
                content=child,
                parent_content=parent,
                keywords=keywords_list[seq] if keywords_list is not None else None,
                embedding=embeddings[seq] if embeddings is not None else None,
            )
            for seq, (child, parent) in enumerate(pieces)
        ]

        # 5.文档+分块同一事务落库
        async with self._uow_factory() as uow:
            await uow.knowledge.save_document(doc)
            await uow.knowledge.save_chunks(chunks)
        logger.info(
            f"user[{user_id}] knowledge base[{kb_id}] imported document[{doc.filename}]: "
            f"{len(content)} chars/{len(pieces)} chunks "
            f"[index={kb.index_method}, chunking={kb.chunk_mode}]"
        )
        if self._quota_service is not None:
            try:
                await self._quota_service.add_usage(user_id, content_bytes)
            except Exception as e:
                logger.warning(f"user[{user_id}] knowledge quota usage update failed: {e}")
        return doc

    async def list_documents(self, user_id: str, kb_id: str) -> List[KnowledgeDocument]:
        """获取知识库的文档列表

        Args:
            user_id: 用户 ID
            kb_id: 知识库 ID
        """
        await self._get_owned_kb(user_id, kb_id)
        async with self._uow_factory() as uow:
            return await uow.knowledge.list_documents_by_kb(kb_id)

    async def delete_document(self, user_id: str, kb_id: str, doc_id: str) -> None:
        """删除文档(级联删除分块)

        Args:
            user_id: 用户 ID
            kb_id: 知识库 ID
            doc_id: 文档 ID
        """
        await self._get_owned_kb(user_id, kb_id)
        doc = await self._get_owned_document(kb_id, doc_id)
        doc_bytes = len(doc.content.encode("utf-8"))
        async with self._uow_factory() as uow:
            await uow.knowledge.delete_document(doc_id)
        if self._quota_service is not None and doc_bytes > 0:
            await self._quota_service.add_usage(user_id, -doc_bytes)
        logger.info(f"user[{user_id}] deleted knowledge base[{kb_id}] document[{doc_id}]")

    # ==================== 分块与向量(管理页维护) ====================

    async def get_document(self, user_id: str, kb_id: str, doc_id: str) -> KnowledgeDocument:
        """获取文档详情(含原文, 供详情页展示)

        Args:
            user_id: 用户 ID
            kb_id: 知识库 ID
            doc_id: 文档 ID
        """
        await self._get_owned_kb(user_id, kb_id)
        return await self._get_owned_document(kb_id, doc_id)

    async def list_chunks(
            self, user_id: str, kb_id: str, doc_id: str,
            offset: int = 0, limit: int = DEFAULT_CHUNK_PAGE_SIZE,
    ) -> Tuple[List[KnowledgeChunk], int]:
        """分页获取文档分块(含检索向量词元视图)

        Returns:
            (当前页分块列表, 文档分块总数); offset 越界时返回空列表与真实总数
        """
        await self._get_owned_kb(user_id, kb_id)
        await self._get_owned_document(kb_id, doc_id)
        safe_offset = max(int(offset), 0)
        safe_limit = max(1, min(int(limit), MAX_CHUNK_PAGE_SIZE))
        async with self._uow_factory() as uow:
            total = await uow.knowledge.count_chunks_by_document(doc_id)
            chunks = await uow.knowledge.list_chunks_by_document(
                doc_id, offset=safe_offset, limit=safe_limit,
            )
        return chunks, total

    async def add_chunk(
            self, user_id: str, kb_id: str, doc_id: str, content: str,
    ) -> KnowledgeChunk:
        """为文档新增分块(追加到末尾, 并同步文档分块计数)

        向量由content经分词器自动生成, 因此新增后即可被检索命中。

        Args:
            user_id: 用户 ID
            kb_id: 知识库 ID
            doc_id: 文档 ID
            content: 内容
        """
        kb = await self._get_owned_kb(user_id, kb_id)
        await self._get_owned_document(kb_id, doc_id)
        chunk = KnowledgeChunk(
            document_id=doc_id, kb_id=kb_id, content=self._validate_chunk_content(content),
        )
        await self._index_single_chunk(kb, chunk)
        async with self._uow_factory() as uow:
            # 轻量定位: max(seq)+1 与计数, 避免为追加分块而全量加载既有分块(含向量)
            next_seq = await uow.knowledge.max_chunk_seq(doc_id) + 1
            total = await uow.knowledge.count_chunks_by_document(doc_id)
            chunk.seq = next_seq
            await uow.knowledge.save_chunk(chunk)
            await uow.knowledge.update_document_chunk_count(doc_id, total + 1)
            saved = await uow.knowledge.get_chunk_by_id(chunk.id)
        logger.info(f"user[{user_id}] document[{doc_id}] added chunk[{chunk.id}]")
        return saved or chunk

    async def update_chunk(
            self, user_id: str, kb_id: str, chunk_id: str, content: str,
    ) -> KnowledgeChunk:
        """编辑分块内容(向量随内容重算, 避免词元与正文漂移)

        Args:
            user_id: 用户 ID
            kb_id: 知识库 ID
            chunk_id: 分块 ID
            content: 内容
        """
        kb = await self._get_owned_kb(user_id, kb_id)
        chunk = await self._get_owned_chunk(kb_id, chunk_id)
        text = self._validate_chunk_content(content)
        if text == chunk.content:
            return chunk
        parent = chunk.parent_content
        if parent:
            # 旧分块没有父段偏移，歧义时只交付编辑后的正文，避免改错其他段落。
            if chunk.content and parent.count(chunk.content) == 1:
                chunk.parent_content = parent.replace(chunk.content, text, 1)
            else:
                chunk.parent_content = None
        chunk.content = text
        await self._index_single_chunk(kb, chunk)
        async with self._uow_factory() as uow:
            if parent and chunk.parent_content and parent != chunk.parent_content:
                await uow.knowledge.update_parent_snapshot(chunk.document_id, parent, chunk.parent_content)
            await uow.knowledge.save_chunk(chunk)
            saved = await uow.knowledge.get_chunk_by_id(chunk_id)
        return saved or chunk

    async def _index_single_chunk(self, kb: KnowledgeBase, chunk: KnowledgeChunk) -> None:
        """沿用导入时的关键词、向量与全文降级策略"""
        keywords, embeddings = await self._build_index_assets(kb, [(chunk.content, chunk.parent_content)])
        chunk.keywords = keywords[0] if keywords else None
        chunk.embedding = embeddings[0] if embeddings else None

    async def update_chunk_vector(
            self, user_id: str, kb_id: str, chunk_id: str, vector: str,
    ) -> KnowledgeChunk:
        """编辑分块检索向量(空串等价清空; 非空按分词器重建向量)

        Args:
            user_id: 用户 ID
            kb_id: 知识库 ID
            chunk_id: 分块 ID
            vector: 向量
        """
        await self._get_owned_kb(user_id, kb_id)
        await self._get_owned_chunk(kb_id, chunk_id)
        async with self._uow_factory() as uow:
            if vector and vector.strip():
                await uow.knowledge.update_chunk_vector(chunk_id, vector)
            else:
                await uow.knowledge.clear_chunk_vector(chunk_id)
            saved = await uow.knowledge.get_chunk_by_id(chunk_id)
        return saved

    async def clear_chunk_vector(
            self, user_id: str, kb_id: str, chunk_id: str,
    ) -> KnowledgeChunk:
        """删除分块检索向量(置NULL: 分块保留但不参与检索)

        Args:
            user_id: 用户 ID
            kb_id: 知识库 ID
            chunk_id: 分块 ID
        """
        await self._get_owned_kb(user_id, kb_id)
        await self._get_owned_chunk(kb_id, chunk_id)
        async with self._uow_factory() as uow:
            await uow.knowledge.clear_chunk_vector(chunk_id)
            saved = await uow.knowledge.get_chunk_by_id(chunk_id)
        return saved

    async def delete_chunk(self, user_id: str, kb_id: str, chunk_id: str) -> None:
        """删除分块(并同步所属文档的分块计数)

        Args:
            user_id: 用户 ID
            kb_id: 知识库 ID
            chunk_id: 分块 ID
        """
        await self._get_owned_kb(user_id, kb_id)
        chunk = await self._get_owned_chunk(kb_id, chunk_id)
        async with self._uow_factory() as uow:
            await uow.knowledge.delete_chunk(chunk_id)
            remaining = await uow.knowledge.count_chunks_by_document(chunk.document_id)
            await uow.knowledge.update_document_chunk_count(chunk.document_id, remaining)
        logger.info(f"user[{user_id}] deleted document[{chunk.document_id}] chunk[{chunk_id}]")

    # ==================== 分段预览 ====================

    async def preview_chunks(
            self,
            user_id: str,
            filename: str,
            content: str,
            encoding: str = "text",
            chunk_mode: str = "general",
            parent_child_mode: str = "paragraph",
            chunk_delimiter: str = "\n",
            preprocessing_rules: Optional[List[str]] = None,
            chunk_size: int = 1024,
            chunk_overlap: int = 50,
            index_method: str = "high_quality",
            limit: int = 50,
    ) -> Tuple[List[KnowledgeChunk], int, bool]:
        """创建向导"预览块": 抽取 → 预处理 → 分段, 不落库、不调用嵌入模型

        Returns:
            (预览分块列表, 分段总数, 是否因 limit 截断)
        """
        # 1.二进制通道抽取(与导入链路同源)
        if encoding == "base64":
            content = self._extract_binary_content(filename, content)
        elif encoding != "text":
            raise BadRequestError(localized("Unsupported content encoding: {encoding}", encoding=encoding))

        # 2.文本预处理
        cleaned = preprocess_text(content, preprocessing_rules)
        if not cleaned or not cleaned.strip():
            raise BadRequestError("Document content cannot be empty")
        if len(cleaned) > MAX_CONTENT_CHARS:
            raise BadRequestError(
                localized("Document content exceeds the limit ({len}/{MAX_CONTENT_CHARS} characters), please split it before importing", len=len(cleaned), MAX_CONTENT_CHARS=MAX_CONTENT_CHARS)
            )

        # 3.按请求配置分段(父子分段不支持经济模式, 归一化时自动修正)
        normalized_mode = self._normalize_chunk_mode(chunk_mode)
        normalized_index = self._normalize_index_method(index_method, normalized_mode)
        preview_kb = KnowledgeBase(
            user_id=user_id,
            name="preview",
            chunk_mode=normalized_mode,
            parent_child_mode=self._normalize_parent_child_mode(parent_child_mode),
            chunk_delimiter=chunk_delimiter if chunk_delimiter is not None else "\n",
            preprocessing_rules=list(preprocessing_rules or []),
            chunk_size=int(chunk_size),
            chunk_overlap=int(chunk_overlap),
            index_method=normalized_index,
        )
        pieces = self._build_pieces(preview_kb, cleaned)

        # 4.截断到 limit 并按索引方式附带关键词(经济模式)
        total = len(pieces)
        safe_limit = max(1, min(int(limit), 200))
        truncated = total > safe_limit
        chunks = [
            KnowledgeChunk(
                document_id="preview",
                kb_id="preview",
                seq=seq,
                content=child,
                parent_content=parent,
                keywords=extract_keywords(child) if normalized_index == "economy" else None,
            )
            for seq, (child, parent) in enumerate(pieces[:safe_limit])
        ]
        return chunks, total, truncated

    # ==================== 检索 ====================

    async def search(
            self,
            user_id: str,
            query: str,
            kb_ids: Optional[List[str]] = None,
            top_k: int = 5,
            extra_tokens: Optional[List[str]] = None,
            fetch_k: Optional[int] = None,
    ) -> KnowledgeSearchResult:
        """跨库检索(按各库retrieval_mode使用对应策略, Agent工具与前端预览共用链路)

        对每个知识库使用其配置的检索模式:
        - keyword: CJK bigram FTS关键词检索(兼容既有)
        - vector: 向量语义检索(pgvector + 嵌入模型)
        - hybrid: FTS + 向量混合 + RRF融合
        - fulltext: 纯PG FTS(不加CJK分词)
        各库结果合并后按rank降序返回。

        Args:
            user_id: 当前用户id(检索范围恒限定其属主库, kb_ids为其子集)
            query: 查询文本
            kb_ids: 限定检索的库id列表(None=全部启用库)
            top_k: 返回条数上限(服务端截断到_MAX_TOP_K)
            extra_tokens: C3查询扩展token(并入OR串提升同义召回, 原词在前优先)
            fetch_k: C3宽召回内部检索条数(None=取top_k; 供上层LLM重排取候选,
                上限_MAX_FETCH_K; 返回条数可能超过top_k, 由调用方截断)

        Returns:
            KnowledgeSearchResult(命中为空时hits=[])
        """
        if not query or not query.strip():
            return KnowledgeSearchResult()

        # 1. 确定检索范围
        async with self._uow_factory() as uow:
            owned = await uow.knowledge.list_knowledge_bases_by_user(
                user_id, enabled_only=True,
            )
            owned_map = {kb.id: kb for kb in owned}
            if kb_ids:
                scoped_ids = [kb_id for kb_id in kb_ids if kb_id in owned_map]
            else:
                scoped_ids = list(owned_map.keys())
            if not scoped_ids:
                return KnowledgeSearchResult()

            # 2. 对每个库按配置模式执行检索
            effective_top_k = max(1, min(int(top_k), _MAX_TOP_K))
            fetch_limit = self._resolve_fetch_limit(effective_top_k, fetch_k)

            all_hits: List[KnowledgeSearchHit] = []
            for kb_id in scoped_ids:
                kb = owned_map[kb_id]
                # 常规检索按库级 top_k 收敛; 宽召回(fetch_k)时按内部候选数取
                if fetch_k is None:
                    per_kb_top_k = max(1, min(fetch_limit, kb.top_k))
                else:
                    per_kb_top_k = fetch_limit

                # 构建检索上下文(嵌入服务按库解析: 库级Ollama地址优先)
                embed_service = self._resolve_embed_service(kb)

                def _fts_search(
                        *, kb_ids=None, query_tsquery="", top_k=per_kb_top_k,
                ):
                    """FTS回调: 透传策略产出的kb范围/tsquery/条数

                    策略以关键字参数调用仓储方法, 回调必须保持同名关键字签名
                    (纯位置参数会导致TypeError→检索被静默降级为空结果)。
                    """
                    return self._search_chunks_with_default(
                        uow, kb_ids or [kb_id], query_tsquery,
                        top_k if top_k is not None else per_kb_top_k,
                    )

                ctx = SearchContext(
                    search_chunks_fn=_fts_search,
                    embed_fn=(
                        (lambda text, svc=embed_service: svc.embed(text))
                        if embed_service else None
                    ),
                )

                # 通过策略工厂创建检索策略
                strategy = create_search_strategy(kb.retrieval_mode)
                try:
                    hits = await strategy.search(
                        ctx=ctx,
                        kb_id=kb_id,
                        kb_name=kb.name,
                        query=query,
                        top_k=per_kb_top_k,
                        similarity_threshold=kb.similarity_threshold,
                        extra_tokens=extra_tokens,
                    )
                    all_hits.extend(hits)
                except Exception as e:
                    logger.warning(
                        f"knowledge base[{kb_id}]({kb.name}) retrieval failed (mode={kb.retrieval_mode}): {e}"
                    )

        # 3. 全局按 rank 降序排序 + 截断 + 内容截断
        all_hits.sort(key=lambda h: h.rank, reverse=True)
        final_hits = all_hits[:fetch_limit]
        for hit in final_hits:
            hit.content = self._truncate_content(hit.content)

        return KnowledgeSearchResult(hits=final_hits, total=len(final_hits))

    async def _search_chunks_with_default(
            self,
            uow,
            kb_ids: List[str],
            query_tsquery: str,
            top_k: int,
    ) -> List[KnowledgeSearchHit]:
        """带默认值的检索回调(给策略工厂用)"""
        return await uow.knowledge.search_chunks(
            kb_ids=kb_ids,
            query_tsquery=query_tsquery,
            top_k=top_k,
        )

    @staticmethod
    def _resolve_fetch_limit(top_k: int, fetch_k: Optional[int]) -> int:
        """L2宽召回: fetch_k显式传入时放宽内部检索数(上限_MAX_FETCH_K)"""
        if fetch_k is None:
            return top_k
        return max(top_k, min(int(fetch_k), _MAX_FETCH_K))

    async def get_capability_hint(
            self, user_id: str, kb_ids: Optional[List[str]] = None,
    ) -> Optional[str]:
        """返回用户知识库能力摘要(供Planner感知, 无启用库时返回None零注入)

        渐进披露(借鉴Hermes): hint仅含库清单摘要, 正文经search_knowledge_base按需拉取。
        kb_ids为会话挂载白名单(None=全部启用库), 仅影响摘要列出的库范围。

        Args:
            user_id: 用户 ID
            kb_ids: 知识库 ID 列表
        """
        try:
            async with self._uow_factory() as uow:
                count = await uow.knowledge.count_enabled_knowledge_bases(user_id)
            if count <= 0:
                return None
            kbs = await self.list_knowledge_bases(user_id)
            allowed = set(kb_ids) if kb_ids else None
            enabled = [
                kb for kb in kbs
                if kb.enabled and (allowed is None or kb.id in allowed)
            ]
            if not enabled:
                return None
            lines = [f"[知识库,共{len(enabled)}个,使用search_knowledge_base检索召回]"]
            for kb in enabled[:10]:
                desc = (kb.description or "")[:50]
                lines.append(f"  - {kb.name}(id={kb.id}): {desc}")
            return "\n".join(lines)
        except Exception as e:
            # 知识库不可用绝不影响会话主链路(对齐记忆/connector降级惯例)
            logger.warning(f"failed to build knowledge base capability summary (degraded to no knowledge base): {e}")
            return None

    # ==================== 内部方法 ====================

    @staticmethod
    def _normalize_chunk_mode(mode: Optional[str]) -> str:
        """分段模式归一化: 仅 general / parent_child"""
        return "parent_child" if (mode or "").strip() == "parent_child" else "general"

    @staticmethod
    def _normalize_parent_child_mode(mode: Optional[str]) -> str:
        """父子分段子模式归一化: 仅 paragraph / fulltext"""
        return "fulltext" if (mode or "").strip() == "fulltext" else "paragraph"

    @staticmethod
    def _normalize_index_method(method: Optional[str], chunk_mode: str = "general") -> str:
        """索引方式归一化: 父子分段不支持经济模式, 强制高质量"""
        normalized = "economy" if (method or "").strip() == "economy" else "high_quality"
        if chunk_mode == "parent_child":
            return "high_quality"
        return normalized

    def _normalize_retrieval_mode(
            self, index_method: str, mode: Optional[str], embedding_available: bool,
    ) -> str:
        """检索方式归一化: 经济模式=关键词; 无可用嵌入服务时向量降级混合

        embedding_available: 知识库级Ollama地址已配置, 或存在全局嵌入服务。
        """
        if index_method == "economy":
            return "keyword"
        normalized = (mode or "").strip()
        if normalized not in ("vector", "fulltext", "hybrid"):
            normalized = "hybrid"
        if normalized == "vector" and not embedding_available:
            # 向量策略缺少嵌入服务时无候选, 降级混合检索(内部自动回退全文)
            normalized = "hybrid"
        return normalized

    def _resolve_embed_service(self, kb: KnowledgeBase) -> Optional[Any]:
        """解析知识库生效的嵌入服务

        知识库配置了Ollama地址时按库级地址/模型构建实例(优先);
        否则回退全局嵌入服务(EMBEDDING_PROVIDER注入), 均无则为None。
        """
        base_url = (kb.embedding_base_url or "").strip()
        if base_url:
            # 容错: 用户只填 host:port 时补全 http 协议
            if "://" not in base_url:
                base_url = f"http://{base_url}"
            return create_embedding_service(
                provider="ollama",
                ollama_base_url=base_url,
                default_model=kb.embedding_model or "bge-m3",
                default_dim=kb.embedding_dim,
            )
        return self._embed_service

    @staticmethod
    def _build_pieces(
            kb: KnowledgeBase, content: str,
    ) -> List[Tuple[str, Optional[str]]]:
        """按知识库分段配置生成 (子块正文, 父块正文) 列表

        通用分段父块为 None; 父子分段的父块为所属段落或整篇文档。
        """
        if kb.chunk_mode == "parent_child":
            return chunk_parent_child(
                content,
                parent_child_mode=kb.parent_child_mode,
                delimiter=kb.chunk_delimiter,
                max_chars=kb.chunk_size,
                overlap=kb.chunk_overlap,
            )
        return [
            (chunk, None)
            for chunk in chunk_general(
                content,
                delimiter=kb.chunk_delimiter,
                max_chars=kb.chunk_size,
                overlap=kb.chunk_overlap,
            )
        ]

    async def _build_index_assets(
            self,
            kb: KnowledgeBase,
            pieces: List[Tuple[str, Optional[str]]],
    ) -> Tuple[Optional[List[List[str]]], Optional[List[Optional[List[float]]]]]:
        """按索引方式生成索引资产

        Returns:
            (经济模式关键词列表, 高质量模式向量列表); 不适用的项为 None
            高质量模式嵌入失败时对应向量为 None(FTS 仍可检索, 不阻断导入)
        """
        if kb.index_method == "economy":
            return [extract_keywords(child) for child, _ in pieces], None
        embed_service = self._resolve_embed_service(kb)
        if embed_service is None:
            return None, None
        embeddings = await embed_service.embed_batch(
            [child for child, _ in pieces],
            kb.embedding_model or None,
        )
        return None, embeddings

    @staticmethod
    def _extract_binary_content(filename: str, content: str) -> str:
        """base64解码并按扩展名抽取二进制文档文本

        抽取后的文本存为文档content(检索索引与回看统一纯文本语义),
        原始字节受MAX_RAW_BYTES约束(与前端导入上限一致),
        抽取失败(ValueError)统一映射为BadRequestError引导用户。
        """
        try:
            raw = base64.b64decode(content, validate=True)
        except (binascii.Error, ValueError):
            raise BadRequestError("The document content is not valid base64")
        if len(raw) > MAX_RAW_BYTES:
            raise BadRequestError(
                localized("The file exceeds the {value} MB limit, please split it before importing", value=MAX_RAW_BYTES // 1024 // 1024)
            )
        if not is_binary_extractable(filename):
            raise BadRequestError(
                localized("The base64 channel only supports PDF/DOCX/XLSX/PPTX (received: {filename}); use the plain text channel for text content", filename=filename)
            )
        try:
            return extract_text(filename, raw)
        except ValueError as e:
            raise BadRequestError(str(e))

    async def _get_owned_kb(self, user_id: str, kb_id: str) -> KnowledgeBase:
        """查询知识库并校验归属(不存在/非本人所有均报错)"""
        async with self._uow_factory() as uow:
            kb = await uow.knowledge.get_knowledge_base_by_id(kb_id)
        if not kb:
            raise NotFoundError(localized("Knowledge base [{kb_id}] not found, please verify and try again", kb_id=kb_id))
        if kb.user_id != user_id:
            raise BadRequestError("You cannot operate on this knowledge base")
        return kb

    async def _get_owned_document(self, kb_id: str, doc_id: str) -> KnowledgeDocument:
        """查询文档并校验归属知识库"""
        async with self._uow_factory() as uow:
            doc = await uow.knowledge.get_document_by_id(doc_id)
        if not doc:
            raise NotFoundError(localized("Document [{doc_id}] not found, please verify and try again", doc_id=doc_id))
        if doc.kb_id != kb_id:
            raise BadRequestError("The document does not belong to this knowledge base")
        return doc

    async def _get_owned_chunk(self, kb_id: str, chunk_id: str) -> KnowledgeChunk:
        """查询分块并校验归属知识库"""
        async with self._uow_factory() as uow:
            chunk = await uow.knowledge.get_chunk_by_id(chunk_id)
        if not chunk:
            raise NotFoundError(localized("Chunk [{chunk_id}] not found, please verify and try again", chunk_id=chunk_id))
        if chunk.kb_id != kb_id:
            raise BadRequestError("The chunk does not belong to this knowledge base")
        return chunk

    @staticmethod
    def _validate_chunk_content(content: str) -> str:
        """校验分块内容(非空 + 长度护栏), 返回去除首尾空白后的正文"""
        text = (content or "").strip()
        if not text:
            raise BadRequestError("Chunk content cannot be empty")
        if len(text) > MAX_CHUNK_CHARS:
            raise BadRequestError(
                localized("Chunk content exceeds the limit ({len}/{MAX_CHUNK_CHARS} characters), please split it before saving", len=len(text), MAX_CHUNK_CHARS=MAX_CHUNK_CHARS)
            )
        return text

    @staticmethod
    def _truncate_content(content: str) -> str:
        """截断返回给Agent的分块内容(上下文护栏)"""
        if len(content) <= _RESULT_CONTENT_MAX_CHARS:
            return content
        return content[:_RESULT_CONTENT_MAX_CHARS] + "…(内容已截断)"