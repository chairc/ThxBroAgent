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

"""基于Postgres的知识库仓储实现(含FTS检索)

风格对齐 infrastructure/repositories/db_project_repository.py。
检索链路: 应用层CJK bigram预分词 → to_tsvector/to_tsquery('simple',…) 参数化写入/查询。
"""
import json
import logging
import math
from typing import List, Optional

from sqlalchemy import ARRAY, Float, bindparam, select, delete, func, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.knowledge.models.knowledge import (
    KnowledgeBase,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSearchHit,
)
from app.domain.knowledge.repositories.knowledge_repository import KnowledgeRepository
from app.domain.knowledge.text.cjk_tokenizer import join_tokens, tokenize
from app.infrastructure.persistence.knowledge.models.knowledge import (
    KnowledgeBaseModel,
    KnowledgeChunkModel,
    KnowledgeDocumentModel,
)

logger = logging.getLogger(__name__)


class DBKnowledgeRepository(KnowledgeRepository):
    """知识库数据库仓储"""

    def __init__(self, db_session: AsyncSession) -> None:
        self.db_session = db_session

    # ==================== 知识库 ====================

    async def save_knowledge_base(self, kb: KnowledgeBase) -> None:
        """保存知识库

        Args:
            kb: 参数
        """
        stmt = select(KnowledgeBaseModel).where(KnowledgeBaseModel.id == kb.id)
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()

        if not record:
            record = KnowledgeBaseModel.from_domain(kb)
            self.db_session.add(record)
        else:
            record.update_from_domain(kb)
        await self.db_session.flush()

    async def get_knowledge_base_by_id(self, kb_id: str) -> Optional[KnowledgeBase]:
        """按 ID 查询知识库

        Args:
            kb_id: 知识库 ID
        """
        record = await self._get_kb_model(kb_id)
        return record.to_domain() if record is not None else None

    async def list_knowledge_bases_by_user(
            self, user_id: str, enabled_only: bool = False,
    ) -> List[KnowledgeBase]:
        """列出用户的知识库

        Args:
            user_id: 用户 ID
            enabled_only: 参数
        """
        stmt = select(KnowledgeBaseModel).where(KnowledgeBaseModel.user_id == user_id)
        if enabled_only:
            stmt = stmt.where(KnowledgeBaseModel.enabled.is_(True))
        stmt = stmt.order_by(KnowledgeBaseModel.created_at.desc())
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def count_enabled_knowledge_bases(self, user_id: str) -> int:
        """统计启用的知识库数

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(func.count())
            .select_from(KnowledgeBaseModel)
            .where(
                KnowledgeBaseModel.user_id == user_id,
                KnowledgeBaseModel.enabled.is_(True),
            )
        )
        result = await self.db_session.execute(stmt)
        return int(result.scalar_one())

    async def delete_knowledge_base(self, kb_id: str) -> None:
        """删除知识库

        Args:
            kb_id: 知识库 ID
        """
        # 显式按序删除, 不依赖具体DB对级联顺序的处理
        await self.db_session.execute(
            delete(KnowledgeChunkModel).where(KnowledgeChunkModel.kb_id == kb_id)
        )
        await self.db_session.execute(
            delete(KnowledgeDocumentModel).where(KnowledgeDocumentModel.kb_id == kb_id)
        )
        await self.db_session.execute(
            delete(KnowledgeBaseModel).where(KnowledgeBaseModel.id == kb_id)
        )

    # ==================== 文档 ====================

    async def save_document(self, doc: KnowledgeDocument) -> None:
        """保存知识库文档

        Args:
            doc: 参数
        """
        self.db_session.add(KnowledgeDocumentModel.from_domain(doc))
        await self.db_session.flush()

    async def get_document_by_id(self, doc_id: str) -> Optional[KnowledgeDocument]:
        """按 ID 查询知识库文档

        Args:
            doc_id: 参数
        """
        stmt = select(KnowledgeDocumentModel).where(KnowledgeDocumentModel.id == doc_id)
        result = await self.db_session.execute(stmt)
        record = result.scalar_one_or_none()
        return record.to_domain() if record is not None else None

    async def list_documents_by_kb(self, kb_id: str) -> List[KnowledgeDocument]:
        """列出知识库文档

        Args:
            kb_id: 知识库 ID
        """
        stmt = (
            select(KnowledgeDocumentModel)
            .where(KnowledgeDocumentModel.kb_id == kb_id)
            .order_by(KnowledgeDocumentModel.created_at.desc())
        )
        result = await self.db_session.execute(stmt)
        return [record.to_domain() for record in result.scalars().all()]

    async def delete_document(self, doc_id: str) -> None:
        """删除知识库文档

        Args:
            doc_id: 参数
        """
        await self.db_session.execute(
            delete(KnowledgeChunkModel).where(KnowledgeChunkModel.document_id == doc_id)
        )
        await self.db_session.execute(
            delete(KnowledgeDocumentModel).where(KnowledgeDocumentModel.id == doc_id)
        )

    async def update_document_chunk_count(self, doc_id: str, chunk_count: int) -> None:
        """更新文档分块计数

        Args:
            doc_id: 参数
            chunk_count: 参数
        """
        await self.db_session.execute(
            update(KnowledgeDocumentModel)
            .where(KnowledgeDocumentModel.id == doc_id)
            .values(chunk_count=chunk_count)
        )

    # ==================== 分块与检索 ====================

    async def save_chunks(self, chunks: List[KnowledgeChunk]) -> None:
        """批量保存文档分块

        Args:
            chunks: 参数
        """
        if not chunks:
            return
        values = []
        for chunk in chunks:
            tokens_text = join_tokens(self._index_tokens(chunk))
            values.append({
                "id": chunk.id,
                "document_id": chunk.document_id,
                "kb_id": chunk.kb_id,
                "seq": chunk.seq,
                "content": chunk.content,
                "parent_content": chunk.parent_content,
                "keywords": chunk.keywords,
                "embedding": chunk.embedding,
                "search_vector": func.to_tsvector("simple", tokens_text),
            })
        stmt = pg_insert(KnowledgeChunkModel).values(values)
        await self.db_session.execute(stmt)

    async def save_chunk(self, chunk: KnowledgeChunk) -> None:
        """保存文档分块

        Args:
            chunk: 参数
        """
        tokens_text = join_tokens(self._index_tokens(chunk))
        search_vector = func.to_tsvector("simple", tokens_text)
        stmt = (
            pg_insert(KnowledgeChunkModel)
            .values({
                "id": chunk.id,
                "document_id": chunk.document_id,
                "kb_id": chunk.kb_id,
                "seq": chunk.seq,
                "content": chunk.content,
                "parent_content": chunk.parent_content,
                "keywords": chunk.keywords,
                "embedding": chunk.embedding,
                "search_vector": search_vector,
            })
            .on_conflict_do_update(
                index_elements=[KnowledgeChunkModel.id],
                set_={
                    "seq": chunk.seq,
                    "content": chunk.content,
                    "parent_content": chunk.parent_content,
                    "keywords": chunk.keywords,
                    "embedding": chunk.embedding,
                    "search_vector": search_vector,
                },
            )
        )
        await self.db_session.execute(stmt)

    @staticmethod
    def _index_tokens(chunk: KnowledgeChunk) -> List[str]:
        """构建FTS索引词元: 经济模式优先用关键词, 否则用正文分词"""
        if chunk.keywords:
            return list(chunk.keywords)
        return tokenize(chunk.content)

    async def update_parent_snapshot(self, document_id: str, previous: str, current: str) -> None:
        """同步同一文档内仍引用旧父块的子块"""
        await self.db_session.execute(
            update(KnowledgeChunkModel)
            .where(
                KnowledgeChunkModel.document_id == document_id,
                KnowledgeChunkModel.parent_content == previous,
            )
            .values(parent_content=current)
        )

    async def get_chunk_by_id(self, chunk_id: str) -> Optional[KnowledgeChunk]:
        """按 ID 查询文档分块

        Args:
            chunk_id: 分块 ID
        """
        stmt = self._chunk_select().where(KnowledgeChunkModel.id == chunk_id)
        result = await self.db_session.execute(stmt)
        row = result.first()
        return self._row_to_chunk(row) if row is not None else None

    async def list_chunks_by_document(
            self, document_id: str, offset: int = 0, limit: Optional[int] = None,
    ) -> List[KnowledgeChunk]:
        """查询文档的分块列表

        Args:
            document_id: 文档 ID
            offset: 偏移量
            limit: 返回数量上限
        """
        stmt = (
            self._chunk_select()
            .where(KnowledgeChunkModel.document_id == document_id)
            .order_by(KnowledgeChunkModel.seq.asc())
        )
        if offset:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        result = await self.db_session.execute(stmt)
        return [self._row_to_chunk(row) for row in result.all()]

    async def update_chunk_vector(self, chunk_id: str, vector_text: str) -> None:
        """更新分块向量

        Args:
            chunk_id: 分块 ID
            vector_text: 参数
        """
        tokens_text = join_tokens(tokenize(vector_text))
        await self.db_session.execute(
            update(KnowledgeChunkModel)
            .where(KnowledgeChunkModel.id == chunk_id)
            .values(search_vector=func.to_tsvector("simple", tokens_text))
        )

    async def clear_chunk_vector(self, chunk_id: str) -> None:
        """清空分块向量

        Args:
            chunk_id: 分块 ID
        """
        await self.db_session.execute(
            update(KnowledgeChunkModel)
            .where(KnowledgeChunkModel.id == chunk_id)
            .values(search_vector=None)
        )

    async def delete_chunk(self, chunk_id: str) -> None:
        """删除文档分块

        Args:
            chunk_id: 分块 ID
        """
        await self.db_session.execute(
            delete(KnowledgeChunkModel).where(KnowledgeChunkModel.id == chunk_id)
        )

    async def count_chunks_by_document(self, document_id: str) -> int:
        """统计文档的分块数

        Args:
            document_id: 文档 ID
        """
        stmt = (
            select(func.count())
            .select_from(KnowledgeChunkModel)
            .where(KnowledgeChunkModel.document_id == document_id)
        )
        result = await self.db_session.execute(stmt)
        return int(result.scalar_one())

    async def sum_document_bytes(self, user_id: str) -> int:
        """统计用户知识库文档原文的 UTF-8 字节数(云空间配额用)

        Args:
            user_id: 用户 ID
        """
        stmt = (
            select(
                func.coalesce(
                    func.sum(func.octet_length(KnowledgeDocumentModel.content)),
                    0,
                )
            )
            .join(
                KnowledgeBaseModel,
                KnowledgeDocumentModel.kb_id == KnowledgeBaseModel.id,
            )
            .where(KnowledgeBaseModel.user_id == user_id)
        )
        result = await self.db_session.execute(stmt)
        return int(result.scalar_one() or 0)

    async def sum_kb_document_bytes(self, kb_id: str) -> int:
        """统计单个知识库文档原文的 UTF-8 字节数(删除知识库扣减配额用)

        Args:
            kb_id: 知识库 ID
        """
        stmt = select(
            func.coalesce(
                func.sum(func.octet_length(KnowledgeDocumentModel.content)),
                0,
            )
        ).where(KnowledgeDocumentModel.kb_id == kb_id)
        result = await self.db_session.execute(stmt)
        return int(result.scalar_one() or 0)

    async def max_chunk_seq(self, document_id: str) -> int:
        """查询文档最大分块序号

        Args:
            document_id: 文档 ID
        """
        stmt = select(func.max(KnowledgeChunkModel.seq)).where(
            KnowledgeChunkModel.document_id == document_id
        )
        result = await self.db_session.execute(stmt)
        value = result.scalar()
        return int(value) if value is not None else -1

    def _chunk_select(self):
        """分块查询基线: ORM实体 + tsvector词元视图(避免依赖驱动对TSVECTOR的回读格式)"""
        vector_lexemes = func.array_to_string(
            func.tsvector_to_array(KnowledgeChunkModel.search_vector), " ",
        ).label("vector_lexemes")
        return select(KnowledgeChunkModel, vector_lexemes)

    @staticmethod
    def _row_to_chunk(row) -> KnowledgeChunk:
        """查询行→领域分块(附search_vector词元视图)"""
        model, vector_lexemes = row
        chunk = model.to_domain()
        chunk.search_vector = vector_lexemes
        return chunk

    async def search_chunks(
            self,
            kb_ids: List[str],
            query_tsquery: str,
            top_k: int,
    ) -> List[KnowledgeSearchHit]:
        """检索文档分块

        Args:
            kb_ids: 参数
            query_tsquery: 参数
            top_k: 参数
        """
        if not kb_ids:
            return []

        # ── 判断检索模式 ──
        is_vector = query_tsquery.strip().startswith("__VECTOR__:")

        if is_vector:
            return await self._vector_search(kb_ids, query_tsquery, top_k)

        return await self._fts_search(kb_ids, query_tsquery, top_k)

    async def _fts_search(
            self,
            kb_ids: List[str],
            query_tsquery: str,
            top_k: int,
    ) -> List[KnowledgeSearchHit]:
        """FTS关键词检索(ts_rank)"""
        if not query_tsquery.strip():
            return []

        ts_query = func.to_tsquery("simple", query_tsquery)
        rank_expr = func.ts_rank(KnowledgeChunkModel.search_vector, ts_query)
        stmt = (
            select(
                KnowledgeChunkModel,
                KnowledgeBaseModel.name.label("kb_name"),
                KnowledgeDocumentModel.filename.label("document_name"),
                rank_expr.label("rank"),
            )
            .join(
                KnowledgeBaseModel,
                KnowledgeBaseModel.id == KnowledgeChunkModel.kb_id,
            )
            .join(
                KnowledgeDocumentModel,
                KnowledgeDocumentModel.id == KnowledgeChunkModel.document_id,
            )
            .where(
                KnowledgeChunkModel.kb_id.in_(kb_ids),
                KnowledgeBaseModel.enabled.is_(True),
                KnowledgeDocumentModel.status == "ready",
                KnowledgeChunkModel.search_vector.op("@@")(ts_query),
            )
            .order_by(rank_expr.desc(), KnowledgeChunkModel.seq.asc())
            .limit(top_k)
        )
        result = await self.db_session.execute(stmt)

        hits = []
        for chunk, kb_name, document_name, rank in result.all():
            hits.append(KnowledgeSearchHit(
                kb_id=chunk.kb_id,
                kb_name=kb_name,
                document_id=chunk.document_id,
                document_name=document_name,
                seq=chunk.seq,
                # 父子分段: 命中子块返回父块全文(Dify 语义)
                content=chunk.parent_content or chunk.content,
                rank=float(rank or 0.0),
            ))
        return hits

    async def _vector_search(
            self,
            kb_ids: List[str],
            vector_query: str,
            top_k: int,
    ) -> List[KnowledgeSearchHit]:
        """向量余弦相似度检索

        使用 PG 原生的 unnest + 数组运算计算余弦相似度,
        不依赖 pgvector 扩展, 兼容 ARRAY(Float) 列。
        """
        # 解析序列化向量: "__VECTOR__:[0.1,0.2,...]"
        vector_str = vector_query[len("__VECTOR__:"):].strip()
        try:
            query_vec = json.loads(vector_str, parse_int=float)
        except (json.JSONDecodeError, ValueError):
            logger.warning("Vector search: failed to deserialize vector, returning empty results")
            return []

        if not isinstance(query_vec, list) or not query_vec:
            return []
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in query_vec):
            return []
        if not any(query_vec):
            return []

        # 使用类型化数组参数，维数不同的行不可比较。零范数不参与除法。
        query_param = bindparam("query_vector", query_vec, type_=ARRAY(Float))
        pairs = func.unnest(KnowledgeChunkModel.embedding, query_param).table_valued(
            "stored", "query",
        ).render_derived()
        stored, query = pairs.c.stored, pairs.c.query
        denominator = func.sqrt(func.sum(stored * stored)) * func.sqrt(func.sum(query * query))
        similarity = select(
            func.sum(stored * query) / func.nullif(denominator, 0.0)
        ).select_from(pairs).scalar_subquery()
        cos_sim = func.coalesce(similarity, 0.0).label("rank")

        stmt = (
            select(
                KnowledgeChunkModel,
                KnowledgeBaseModel.name.label("kb_name"),
                KnowledgeDocumentModel.filename.label("document_name"),
                cos_sim.label("rank"),
            )
            .join(
                KnowledgeBaseModel,
                KnowledgeBaseModel.id == KnowledgeChunkModel.kb_id,
            )
            .join(
                KnowledgeDocumentModel,
                KnowledgeDocumentModel.id == KnowledgeChunkModel.document_id,
            )
            .where(
                KnowledgeChunkModel.kb_id.in_(kb_ids),
                KnowledgeBaseModel.enabled.is_(True),
                KnowledgeDocumentModel.status == "ready",
                KnowledgeChunkModel.embedding.isnot(None),
                func.cardinality(KnowledgeChunkModel.embedding) == len(query_vec),
            )
            .order_by(cos_sim.desc())
            .limit(top_k)
        )
        result = await self.db_session.execute(stmt)

        hits = []
        for chunk, kb_name, document_name, rank in result.all():
            hits.append(KnowledgeSearchHit(
                kb_id=chunk.kb_id,
                kb_name=kb_name,
                document_id=chunk.document_id,
                document_name=document_name,
                seq=chunk.seq,
                # 父子分段: 命中子块返回父块全文(Dify 语义)
                content=chunk.parent_content or chunk.content,
                rank=float(rank or 0.0),
            ))
        return hits

    async def _get_kb_model(self, kb_id: str) -> Optional[KnowledgeBaseModel]:
        """按id查询知识库ORM模型"""
        stmt = select(KnowledgeBaseModel).where(KnowledgeBaseModel.id == kb_id)
        result = await self.db_session.execute(stmt)
        return result.scalar_one_or_none()
