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

"""知识库ORM模型(知识库/文档/分块三表)

设计要点:
- 风格对齐 infrastructure/models/project.py
- knowledge_chunks.search_vector: 应用层CJK bigram预分词后由仓储以
  func.to_tsvector('simple', tokens) 参数化写入, GIN索引加速(避免依赖zhparser等DB扩展)
- 级联删除: documents→kb_id, chunks→document_id 均为 ON DELETE CASCADE
"""
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import String, DateTime, Text, Integer, Float, Index, text, ForeignKey, PrimaryKeyConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR

from app.infrastructure.persistence.base import Base
from app.domain.knowledge.models.knowledge import KnowledgeBase, KnowledgeChunk, KnowledgeDocument


class KnowledgeBaseModel(Base):
    """知识库ORM模型"""
    __tablename__ = "knowledge_bases"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_knowledge_bases_id"),
        {"comment": "知识库表"},
    )

    id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )  # 知识库id
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)  # 归属用户
    name: Mapped[str] = mapped_column(String(255), nullable=False)  # 知识库名称
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''::text"),
    )  # 知识库描述
    icon: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 头像图标(emoji或标识)
    scope: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        server_default=text("'user'"),
    )  # 作用域: user/system(管理员公共库)
    enabled: Mapped[bool] = mapped_column(
        nullable=False,
        server_default=text("true"),
    )  # 是否启用
    # ── 分段设置 ──
    chunk_mode: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        server_default=text("'general'"),
    )  # 分段模式: general/parent_child
    parent_child_mode: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        server_default=text("'paragraph'"),
    )  # 父子分段子模式: paragraph/fulltext
    chunk_delimiter: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'\\n'"),
    )  # 分段标识符
    preprocessing_rules: Mapped[list] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )  # 文本预处理规则
    # ── 索引方式 ──
    index_method: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        server_default=text("'high_quality'"),
    )  # 索引方式: high_quality/economy
    # ── 检索配置 ──
    retrieval_mode: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        server_default=text("'hybrid'"),
    )  # 检索模式: vector/hybrid/fulltext/keyword
    embedding_base_url: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
        server_default=text("''::character varying"),
    )  # Ollama嵌入服务地址(空=全局默认)
    embedding_model: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''::character varying"),
    )  # 嵌入模型名称
    embedding_dim: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("768"),
    )  # 嵌入向量维度
    similarity_threshold: Mapped[float] = mapped_column(
        # PostgreSQL NUMERIC(3,2) 存储 0.00~1.00, 但用 Float 更简便
        Float,
        nullable=False,
        server_default=text("0.5"),
    )  # Score阈值(0.0~1.0, 0=不启用)
    top_k: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("3"),
    )  # 检索返回条数Top K
    rerank_model: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        server_default=text("''::character varying"),
    )  # Rerank模型名称
    chunk_size: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("1024"),
    )  # 分段最大长度
    chunk_overlap: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("50"),
    )  # 分段重叠长度
    # ── 时间字段 ──
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 创建时间
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
        onupdate=datetime.now,
    )  # 更新时间

    @classmethod
    def from_domain(cls, kb: KnowledgeBase) -> "KnowledgeBaseModel":
        """从知识库领域模型构建ORM模型

        Args:
            kb: 知识库
        """
        return cls(
            **kb.model_dump(
                mode="python",
                exclude={"created_at", "updated_at"},
            )
        )

    def to_domain(self) -> KnowledgeBase:
        """将ORM模型转换为领域模型"""
        return KnowledgeBase.model_validate(self, from_attributes=True)

    def update_from_domain(self, kb: KnowledgeBase) -> None:
        """从领域模型更新ORM数据

        Args:
            kb: 知识库
        """
        data = kb.model_dump(
            mode="python",
            exclude={"id", "user_id", "created_at", "updated_at"},
        )
        for field, value in data.items():
            setattr(self, field, value)


class KnowledgeDocumentModel(Base):
    """知识文档ORM模型"""
    __tablename__ = "knowledge_documents"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_knowledge_documents_id"),
        Index("ix_knowledge_documents_kb_id", "kb_id"),
        {"comment": "知识文档表"},
    )

    id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )  # 文档id
    kb_id: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE", name="fk_knowledge_documents_kb"),
        nullable=False,
    )  # 所属知识库
    filename: Mapped[str] = mapped_column(String(512), nullable=False)  # 文档名
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''::text"),
    )  # 文档原文
    char_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )  # 原文字符数
    chunk_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )  # 分块数量
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        server_default=text("'ready'"),
    )  # 状态: ready/failed(预留)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 创建时间

    @classmethod
    def from_domain(cls, doc: KnowledgeDocument) -> "KnowledgeDocumentModel":
        """从文档领域模型构建ORM模型

        Args:
            doc: 文档
        """
        return cls(
            **doc.model_dump(
                mode="python",
                exclude={"created_at"},
            )
        )

    def to_domain(self) -> KnowledgeDocument:
        """将ORM模型转换为领域模型"""
        return KnowledgeDocument.model_validate(self, from_attributes=True)


class KnowledgeChunkModel(Base):
    """知识分块ORM模型(FTS + 向量检索单元)"""
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_knowledge_chunks_id"),
        Index("ix_knowledge_chunks_kb_seq", "kb_id", "seq"),
        Index("ix_knowledge_chunks_document_id", "document_id"),
        Index("ix_knowledge_chunks_search_vector", "search_vector", postgresql_using="gin"),
        # embedding 为 ARRAY(Float), 检索由应用层 unnest 计算余弦相似度;
        # 不使用 pgvector/ivfflat, 避免依赖 vector 扩展(纯 postgres 镜像亦可运行)
        {"comment": "知识分块表(FTS+向量)"},
    )

    id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )  # 分块id
    document_id: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("knowledge_documents.id", ondelete="CASCADE", name="fk_knowledge_chunks_document"),
        nullable=False,
    )  # 所属文档
    kb_id: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE", name="fk_knowledge_chunks_kb"),
        nullable=False,
    )  # 所属知识库(冗余,检索免JOIN)
    seq: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )  # 块序号(文档内从0递增)
    content: Mapped[str] = mapped_column(Text, nullable=False)  # 分块正文(子块)
    # 父块正文(父子分段命中后返回父块全文; 通用分段为NULL)
    parent_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 经济模式关键词(每块10个; 高质量模式为NULL)
    keywords: Mapped[Optional[Any]] = mapped_column(ARRAY(String), nullable=True)
    # FTS向量(PG tsvector无内置Python映射类型, 统一以Any标注; 仓储层参数化写入)
    search_vector: Mapped[Optional[Any]] = mapped_column(TSVECTOR)
    # 语义向量(由embedding_model生成, 用于向量/混合检索; ARRAY(Float)兼容pgvector)
    embedding: Mapped[Optional[Any]] = mapped_column(ARRAY(Float), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(0)"),
    )  # 创建时间

    def to_domain(self) -> KnowledgeChunk:
        """将ORM模型转换为领域模型(search_vector为检索内部字段,不进领域模型)"""
        return KnowledgeChunk(
            id=self.id,
            document_id=self.document_id,
            kb_id=self.kb_id,
            seq=self.seq,
            content=self.content,
            parent_content=self.parent_content,
            keywords=list(self.keywords) if self.keywords else None,
        )