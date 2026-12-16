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

"""知识库请求/响应Schema

风格对齐 interfaces/schemas/project.py, 全部使用Pydantic BaseModel。
"""
from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

# 单文档上限常量(单一事实源: 服务层/抽取器, schema层复用防双处漂移)
from app.application.knowledge.service import MAX_CHUNK_CHARS
from app.domain.knowledge.parsing.binary_extractors import MAX_RAW_BYTES


class KnowledgeBaseCreateRequest(BaseModel):
    """创建知识库请求"""
    name: str = Field(..., min_length=1, max_length=50, description="知识库名称")
    description: str = Field(default="", max_length=500, description="知识库描述")
    icon: str = Field(default="", max_length=64, description="头像图标(emoji或标识)")
    # ── 分段设置 ──
    chunk_mode: str = Field(default="general", description="分段模式: general/parent_child")
    parent_child_mode: str = Field(
        default="paragraph", description="父子分段子模式: paragraph/fulltext",
    )
    chunk_delimiter: str = Field(default="\n", max_length=32, description="分段标识符")
    preprocessing_rules: List[str] = Field(
        default_factory=list,
        description="预处理规则: remove_extra_spaces / remove_urls_emails",
    )
    chunk_size: int = Field(default=1024, ge=100, le=4000, description="分段最大长度")
    chunk_overlap: int = Field(default=50, ge=0, le=500, description="分段重叠长度")
    # ── 索引方式 ──
    index_method: str = Field(
        default="high_quality", description="索引方式: high_quality/economy",
    )
    embedding_base_url: str = Field(
        default="", max_length=512,
        description="Ollama嵌入服务地址(如 http://192.168.1.10:11434, 空=全局默认)",
    )
    embedding_model: str = Field(default="", description="嵌入模型名称(空=全局默认)")
    embedding_dim: int = Field(default=768, ge=64, le=4096, description="嵌入向量维度")
    # ── 检索设置 ──
    retrieval_mode: str = Field(
        default="hybrid", description="检索方式: vector/fulltext/hybrid/keyword",
    )
    top_k: int = Field(default=3, ge=1, le=10, description="Top K")
    similarity_threshold: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Score阈值(0=不启用)",
    )
    rerank_model: str = Field(default="", description="Rerank模型名称(空=不启用)")


class KnowledgeBaseUpdateRequest(BaseModel):
    """更新知识库请求(仅更新显式传入字段)"""
    name: Optional[str] = Field(default=None, min_length=1, max_length=50, description="知识库名称")
    description: Optional[str] = Field(default=None, max_length=500, description="知识库描述")
    icon: Optional[str] = Field(default=None, max_length=64, description="头像图标")
    enabled: Optional[bool] = Field(default=None, description="是否启用")
    chunk_mode: Optional[str] = Field(default=None, description="分段模式")
    parent_child_mode: Optional[str] = Field(default=None, description="父子分段子模式")
    chunk_delimiter: Optional[str] = Field(default=None, max_length=32, description="分段标识符")
    preprocessing_rules: Optional[List[str]] = Field(default=None, description="预处理规则")
    chunk_size: Optional[int] = Field(default=None, ge=100, le=4000, description="分段最大长度")
    chunk_overlap: Optional[int] = Field(default=None, ge=0, le=500, description="分段重叠长度")
    index_method: Optional[str] = Field(default=None, description="索引方式")
    embedding_base_url: Optional[str] = Field(default=None, max_length=512, description="Ollama嵌入服务地址")
    embedding_model: Optional[str] = Field(default=None, description="嵌入模型名称")
    embedding_dim: Optional[int] = Field(default=None, ge=64, le=4096, description="嵌入向量维度")
    retrieval_mode: Optional[str] = Field(default=None, description="检索方式")
    top_k: Optional[int] = Field(default=None, ge=1, le=10, description="Top K")
    similarity_threshold: Optional[float] = Field(
        default=None, ge=0.0, le=1.0, description="Score阈值",
    )
    rerank_model: Optional[str] = Field(default=None, description="Rerank模型名称")


class KnowledgeBaseItem(BaseModel):
    """知识库条目"""
    kb_id: str
    name: str
    description: str = ""
    icon: str = ""
    scope: str = "user"
    enabled: bool = True
    chunk_mode: str = "general"
    parent_child_mode: str = "paragraph"
    chunk_delimiter: str = "\n"
    preprocessing_rules: List[str] = Field(default_factory=list)
    index_method: str = "high_quality"
    retrieval_mode: str = "hybrid"
    embedding_base_url: str = ""
    embedding_model: str = ""
    embedding_dim: int = 768
    similarity_threshold: float = 0.5
    top_k: int = 3
    rerank_model: str = ""
    chunk_size: int = 1024
    chunk_overlap: int = 50
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ListKnowledgeBaseResponse(BaseModel):
    """知识库列表响应"""
    knowledge_bases: List[KnowledgeBaseItem]


class CreateKnowledgeBaseResponse(BaseModel):
    """创建知识库响应(返回知识库id)"""
    kb_id: str


class KnowledgeDocumentImportRequest(BaseModel):
    """导入文档请求

    通道一(encoding=text): content为纯文本, 上限MAX_CONTENT_CHARS(服务层二次校验);
    通道二(encoding=base64): content为二进制文件(PDF/DOCX/XLSX/PPTX)的base64编码,
    解码后字节数受MAX_RAW_BYTES约束——content字段上限按base64膨胀(4/3)+余量取宽,
    两通道共享该字段上限, 精确上限由服务层按通道分别校验。
    """
    filename: str = Field(..., min_length=1, max_length=200, description="文档名(含扩展名)")
    content: str = Field(
        ...,
        min_length=1,
        max_length=int(MAX_RAW_BYTES * 4 / 3) + 128,
        description="文档内容(纯文本 或 base64编码, 见encoding)",
    )
    encoding: Literal["text", "base64"] = Field(
        default="text", description="内容编码: text纯文本 / base64二进制文件(服务端抽取)",
    )


class KnowledgeDocumentItem(BaseModel):
    """文档条目"""
    doc_id: str
    filename: str
    char_count: int = 0
    chunk_count: int = 0
    status: str = "ready"
    created_at: Optional[datetime] = None


class ListKnowledgeDocumentResponse(BaseModel):
    """文档列表响应"""
    documents: List[KnowledgeDocumentItem]


class CreateKnowledgeDocumentResponse(BaseModel):
    """导入文档响应"""
    doc_id: str
    chunk_count: int = 0


class KnowledgeDocumentDetailItem(BaseModel):
    """文档详情条目(含原文, 供详情页展示)"""
    doc_id: str
    filename: str
    content: str = ""
    char_count: int = 0
    chunk_count: int = 0
    status: str = "ready"
    created_at: Optional[datetime] = None


class KnowledgeChunkItem(BaseModel):
    """知识分块条目(含检索向量词元视图)"""
    chunk_id: str
    document_id: str
    kb_id: str
    seq: int = 0
    content: str = ""
    char_count: int = 0
    search_vector: Optional[str] = Field(
        default=None, description="检索向量词元(空格分隔); None=未建立向量(不可被检索)",
    )


class ListKnowledgeChunkResponse(BaseModel):
    """分块列表响应(分页)"""
    chunks: List[KnowledgeChunkItem]
    total: int = 0


class KnowledgeChunkCreateRequest(BaseModel):
    """新增分块请求(向量由content自动分词生成)"""
    content: str = Field(..., min_length=1, max_length=MAX_CHUNK_CHARS, description="分块正文")


class KnowledgeChunkUpdateRequest(BaseModel):
    """编辑分块内容请求(向量随内容重算)"""
    content: str = Field(..., min_length=1, max_length=MAX_CHUNK_CHARS, description="分块正文")


class KnowledgeChunkVectorRequest(BaseModel):
    """编辑分块检索向量请求(空串等价清空)"""
    vector: str = Field(default="", description="检索词元文本, 以空格或标点分隔")


class CreateKnowledgeChunkResponse(BaseModel):
    """新增分块响应"""
    chunk_id: str
    seq: int = 0


class KnowledgeSearchRequest(BaseModel):
    """知识检索请求(前端预览, Agent工具同链路复用服务层)"""
    query: str = Field(..., min_length=1, max_length=500, description="查询文本")
    kb_ids: Optional[List[str]] = Field(default=None, description="限定检索的库id(None=全部启用库)")
    top_k: int = Field(default=3, ge=1, le=10, description="返回条数上限")


class KnowledgeSearchHitItem(BaseModel):
    """检索命中项"""
    kb_id: str
    kb_name: str
    document_id: str
    document_name: str
    seq: int
    content: str
    rank: float = 0.0


class KnowledgeSearchResponse(BaseModel):
    """知识检索响应"""
    hits: List[KnowledgeSearchHitItem]
    total: int = 0


class KnowledgePreviewRequest(BaseModel):
    """分段预览请求(创建流程"预览块", 不落库)

    content 支持纯文本(text)或二进制文件base64(base64, 服务端抽取)。
    分段参数与知识库创建参数同源, 前端实时调节后即时预览。
    """
    filename: str = Field(default="预览.txt", max_length=200, description="文档名(含扩展名)")
    content: str = Field(..., min_length=1, description="文档内容(纯文本或base64)")
    encoding: Literal["text", "base64"] = Field(default="text", description="内容编码")
    chunk_mode: str = Field(default="general", description="分段模式: general/parent_child")
    parent_child_mode: str = Field(default="paragraph", description="paragraph/fulltext")
    chunk_delimiter: str = Field(default="\n", max_length=32, description="分段标识符")
    preprocessing_rules: List[str] = Field(default_factory=list, description="预处理规则")
    chunk_size: int = Field(default=1024, ge=100, le=4000, description="分段最大长度")
    chunk_overlap: int = Field(default=50, ge=0, le=500, description="分段重叠长度")
    index_method: str = Field(default="high_quality", description="索引方式")
    limit: int = Field(default=50, ge=1, le=200, description="预览最大块数")


class KnowledgePreviewChunkItem(BaseModel):
    """预览分块条目"""
    seq: int
    content: str
    parent_content: Optional[str] = None
    keywords: Optional[List[str]] = None
    char_count: int = 0


class KnowledgePreviewResponse(BaseModel):
    """分段预览响应"""
    chunks: List[KnowledgePreviewChunkItem]
    total: int = 0
    truncated: bool = False
