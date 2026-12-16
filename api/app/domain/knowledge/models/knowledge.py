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

"""知识库领域模型: 用户私有文档知识库(分块+FTS检索)

设计要点:
- 严格遵循项目既有 DDD 分层, 风格对齐 domain/models/project.py
- scope 预留 user/system 两级(user 可用; system 为管理员公共库,治理UI后续版本)
- 所有持久化时间字段为 naive datetime(对齐落库红线: DB 列为 TIMESTAMP WITHOUT TIME ZONE)
"""
import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class KnowledgeBase(BaseModel):
    """知识库领域模型

    知识库是"文档的分组容器": 用户可创建知识库并导入文本文档,
    文档分块后建立FTS索引, 供Agent会话内检索召回。
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 知识库id
    user_id: str                                               # 归属用户
    name: str                                                  # 知识库名称
    description: str = ""                                      # 知识库描述
    icon: str = ""                                             # 头像图标(emoji或标识, 空=默认)
    scope: str = "user"                                        # 作用域: user(私有)/system(公共,管理员配置)
    enabled: bool = True                                       # 是否启用(禁用后Agent不可检索)
    # ── 分段设置(通用) ──
    chunk_mode: str = Field(
        default="general",
        description="分段模式: general(通用) / parent_child(父子分段)",
    )
    parent_child_mode: str = Field(
        default="paragraph",
        description="父子分段子模式: paragraph(段落) / fulltext(全文, 整篇作父块直接检索)",
    )
    chunk_delimiter: str = Field(default="\n", description="分段标识符(默认换行)")
    preprocessing_rules: List[str] = Field(
        default_factory=list,
        description="文本预处理规则: remove_extra_spaces(替换连续空格/换行/制表符) / remove_urls_emails(删除URL与邮箱)",
    )
    # ── 索引方式 ──
    index_method: str = Field(
        default="high_quality",
        description="索引方式: high_quality(高质量嵌入) / economy(经济模式, 每块10关键词)",
    )
    # ── 检索设置 ──
    retrieval_mode: str = Field(
        default="hybrid",
        description="检索方式: vector(向量) / fulltext(全文) / hybrid(混合) / keyword(关键词,经济模式)",
    )
    embedding_base_url: str = Field(
        default="",
        description="Ollama嵌入服务地址(如 http://192.168.1.10:11434, 空=用全局默认)",
    )
    embedding_model: str = Field(
        default="",
        description="嵌入模型名称(高质量模式使用, 空则用全局默认)",
    )
    embedding_dim: int = Field(default=768, description="嵌入向量维度")
    similarity_threshold: float = Field(
        default=0.5, ge=0.0, le=1.0,
        description="Score阈值(仅返回score>=此值的结果; 0=不启用)",
    )
    top_k: int = Field(default=3, ge=1, le=10, description="检索返回条数Top K")
    rerank_model: str = Field(default="", description="Rerank模型名称(空=不启用重排)")
    chunk_size: int = Field(default=1024, ge=100, le=4000, description="分段最大长度(字符数)")
    chunk_overlap: int = Field(default=50, ge=0, le=500, description="分段重叠长度(字符数)")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class KnowledgeDocument(BaseModel):
    """知识文档领域模型: 知识库中的单个文档(原文+分块元数据)"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 文档id
    kb_id: str                                                 # 所属知识库
    filename: str                                              # 文档名(含扩展名)
    content: str = ""                                          # 文档原文(重分块依据)
    char_count: int = 0                                        # 原文字符数
    chunk_count: int = 0                                       # 分块数量
    status: str = "ready"                                      # 状态: ready(已索引)/failed(预留)
    created_at: datetime = Field(default_factory=datetime.now)


class KnowledgeChunk(BaseModel):
    """知识分块领域模型: 检索的最小单元

    search_vector 为只读视图(检索词元以空格分隔), 由仓储经 tsvector_to_array 回读,
    供管理页查看/编辑; 写入时该字段被忽略(统一由 content 重新分词生成)。
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # 分块id
    document_id: str                                           # 所属文档
    kb_id: str                                                 # 所属知识库(冗余,检索免JOIN)
    seq: int = 0                                               # 块序号(文档内从0递增)
    content: str = ""                                          # 分块正文(子块)
    parent_content: Optional[str] = None                       # 父块正文(父子分段命中后返回)
    keywords: Optional[List[str]] = None                       # 经济模式关键词(10个)
    embedding: Optional[List[float]] = None                    # 高质量模式向量(仓储写入)
    search_vector: Optional[str] = None                        # 检索词元视图(空格分隔; None=未建立向量)


class KnowledgeSearchHit(BaseModel):
    """知识检索命中项(Agent工具返回结构)"""
    kb_id: str                                                 # 命中知识库id
    kb_name: str                                               # 命中知识库名称
    document_id: str                                           # 命中文档id
    document_name: str                                         # 命中文档名
    seq: int                                                   # 块序号
    content: str                                               # 分块正文(服务层截断)
    rank: float = 0.0                                          # ts_rank相关性得分


class KnowledgeSearchResult(BaseModel):
    """知识检索结果集"""
    hits: List[KnowledgeSearchHit] = Field(default_factory=list)
    total: int = 0                                             # 命中总数(等于len(hits),冗余便于消费)
