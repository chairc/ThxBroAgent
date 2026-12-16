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

"""知识库路由 - 库CRUD + 文档导入管理 + 检索预览

路由前缀: /knowledge, tags=["知识库模块"]
鉴权: 全部端点 Depends(get_current_user_id), 服务层带归属校验
"""
import logging

from fastapi import APIRouter, Depends, Query

from app.application.knowledge.service import (
    DEFAULT_CHUNK_PAGE_SIZE,
    MAX_CHUNK_PAGE_SIZE,
    KnowledgeService,
)
from app.core.security import get_current_user_id
from app.interfaces.schemas import Response, as_utc
from app.interfaces.schemas.knowledge.knowledge import (
    CreateKnowledgeBaseResponse,
    CreateKnowledgeChunkResponse,
    CreateKnowledgeDocumentResponse,
    KnowledgeBaseCreateRequest,
    KnowledgeBaseItem,
    KnowledgeBaseUpdateRequest,
    KnowledgeChunkCreateRequest,
    KnowledgeChunkItem,
    KnowledgeChunkUpdateRequest,
    KnowledgeChunkVectorRequest,
    KnowledgeDocumentDetailItem,
    KnowledgeDocumentImportRequest,
    KnowledgeDocumentItem,
    KnowledgePreviewChunkItem,
    KnowledgePreviewRequest,
    KnowledgePreviewResponse,
    KnowledgeSearchHitItem,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    ListKnowledgeBaseResponse,
    ListKnowledgeChunkResponse,
    ListKnowledgeDocumentResponse,
)
from app.bootstrap.wiring.knowledge import get_knowledge_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/knowledge", tags=["知识库模块"])


def _to_kb_item(kb) -> KnowledgeBaseItem:
    """知识库领域模型→Schema(时间字段统一经 as_utc 补UTC标识)"""
    return KnowledgeBaseItem(
        kb_id=kb.id,
        name=kb.name,
        description=kb.description,
        icon=kb.icon,
        scope=kb.scope,
        enabled=kb.enabled,
        chunk_mode=kb.chunk_mode,
        parent_child_mode=kb.parent_child_mode,
        chunk_delimiter=kb.chunk_delimiter,
        preprocessing_rules=kb.preprocessing_rules,
        index_method=kb.index_method,
        retrieval_mode=kb.retrieval_mode,
        embedding_base_url=kb.embedding_base_url,
        embedding_model=kb.embedding_model,
        embedding_dim=kb.embedding_dim,
        similarity_threshold=kb.similarity_threshold,
        top_k=kb.top_k,
        rerank_model=kb.rerank_model,
        chunk_size=kb.chunk_size,
        chunk_overlap=kb.chunk_overlap,
        created_at=as_utc(kb.created_at),
        updated_at=as_utc(kb.updated_at),
    )


def _to_doc_item(doc) -> KnowledgeDocumentItem:
    """文档领域模型→Schema"""
    return KnowledgeDocumentItem(
        doc_id=doc.id,
        filename=doc.filename,
        char_count=doc.char_count,
        chunk_count=doc.chunk_count,
        status=doc.status,
        created_at=as_utc(doc.created_at),
    )


def _to_doc_detail_item(doc) -> KnowledgeDocumentDetailItem:
    """文档领域模型→详情Schema(含原文)"""
    return KnowledgeDocumentDetailItem(
        doc_id=doc.id,
        filename=doc.filename,
        content=doc.content,
        char_count=doc.char_count,
        chunk_count=doc.chunk_count,
        status=doc.status,
        created_at=as_utc(doc.created_at),
    )


def _to_chunk_item(chunk) -> KnowledgeChunkItem:
    """分块领域模型→Schema(检索向量为词元视图, None=未建立)"""
    return KnowledgeChunkItem(
        chunk_id=chunk.id,
        document_id=chunk.document_id,
        kb_id=chunk.kb_id,
        seq=chunk.seq,
        content=chunk.content,
        char_count=len(chunk.content),
        search_vector=chunk.search_vector,
    )


@router.get(
    path="",
    response_model=Response[ListKnowledgeBaseResponse],
    summary="我的知识库列表",
)
async def list_knowledge_bases(
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[ListKnowledgeBaseResponse]:
    """列出知识库

    Args:
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    kbs = await service.list_knowledge_bases(current_user_id)
    return Response.success(
        data=ListKnowledgeBaseResponse(knowledge_bases=[_to_kb_item(kb) for kb in kbs])
    )


@router.post(
    path="",
    response_model=Response[CreateKnowledgeBaseResponse],
    summary="创建知识库",
)
async def create_knowledge_base(
        request: KnowledgeBaseCreateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[CreateKnowledgeBaseResponse]:
    """创建知识库

    Args:
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    kb = await service.create_knowledge_base(
        user_id=current_user_id,
        name=request.name,
        description=request.description,
        icon=request.icon,
        chunk_mode=request.chunk_mode,
        parent_child_mode=request.parent_child_mode,
        chunk_delimiter=request.chunk_delimiter,
        preprocessing_rules=request.preprocessing_rules,
        chunk_size=request.chunk_size,
        chunk_overlap=request.chunk_overlap,
        index_method=request.index_method,
        retrieval_mode=request.retrieval_mode,
        embedding_base_url=request.embedding_base_url,
        embedding_model=request.embedding_model,
        embedding_dim=request.embedding_dim,
        similarity_threshold=request.similarity_threshold,
        top_k=request.top_k,
        rerank_model=request.rerank_model,
    )
    return Response.success(
        msg="创建知识库成功",
        data=CreateKnowledgeBaseResponse(kb_id=kb.id),
    )


@router.post(
    path="/{kb_id}/update",
    response_model=Response[KnowledgeBaseItem],
    summary="更新知识库(名称/描述/启停)",
)
async def update_knowledge_base(
        kb_id: str,
        request: KnowledgeBaseUpdateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[KnowledgeBaseItem]:
    """更新知识库

    Args:
        kb_id: 知识库 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    kb = await service.update_knowledge_base(
        user_id=current_user_id,
        kb_id=kb_id,
        name=request.name,
        description=request.description,
        icon=request.icon,
        enabled=request.enabled,
        chunk_mode=request.chunk_mode,
        parent_child_mode=request.parent_child_mode,
        chunk_delimiter=request.chunk_delimiter,
        preprocessing_rules=request.preprocessing_rules,
        chunk_size=request.chunk_size,
        chunk_overlap=request.chunk_overlap,
        index_method=request.index_method,
        retrieval_mode=request.retrieval_mode,
        embedding_base_url=request.embedding_base_url,
        embedding_model=request.embedding_model,
        embedding_dim=request.embedding_dim,
        similarity_threshold=request.similarity_threshold,
        top_k=request.top_k,
        rerank_model=request.rerank_model,
    )
    return Response.success(msg="更新知识库成功", data=_to_kb_item(kb))


@router.post(
    path="/{kb_id}/delete",
    response_model=Response,
    summary="删除知识库",
    description="删除知识库将级联删除其全部文档与分块索引。",
)
async def delete_knowledge_base(
        kb_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    """删除知识库

    Args:
        kb_id: 知识库 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.delete_knowledge_base(current_user_id, kb_id)
    return Response.success(msg="删除知识库成功")


@router.get(
    path="/{kb_id}/documents",
    response_model=Response[ListKnowledgeDocumentResponse],
    summary="知识库文档列表",
)
async def list_documents(
        kb_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[ListKnowledgeDocumentResponse]:
    """列出文档

    Args:
        kb_id: 知识库 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    documents = await service.list_documents(current_user_id, kb_id)
    return Response.success(
        data=ListKnowledgeDocumentResponse(documents=[_to_doc_item(doc) for doc in documents])
    )


@router.post(
    path="/{kb_id}/documents",
    response_model=Response[CreateKnowledgeDocumentResponse],
    summary="导入文档",
    description="导入纯文本文档, 或以base64通道导入PDF/DOCX/XLSX/PPTX(服务端抽取文本); 单文档≤2MB字符/字节。",
)
async def import_document(
        kb_id: str,
        request: KnowledgeDocumentImportRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[CreateKnowledgeDocumentResponse]:
    """导入文档

    Args:
        kb_id: 知识库 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    doc = await service.add_document(
        user_id=current_user_id,
        kb_id=kb_id,
        filename=request.filename,
        content=request.content,
        encoding=request.encoding,
    )
    return Response.success(
        msg="导入文档成功",
        data=CreateKnowledgeDocumentResponse(doc_id=doc.id, chunk_count=doc.chunk_count),
    )


@router.post(
    path="/{kb_id}/documents/{doc_id}/delete",
    response_model=Response,
    summary="删除文档",
    description="删除文档将级联删除其全部分块索引。",
)
async def delete_document(
        kb_id: str,
        doc_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    """删除文档

    Args:
        kb_id: 知识库 ID
        doc_id: 文档 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.delete_document(current_user_id, kb_id, doc_id)
    return Response.success(msg="删除文档成功")


@router.get(
    path="/{kb_id}/documents/{doc_id}",
    response_model=Response[KnowledgeDocumentDetailItem],
    summary="文档详情",
    description="返回文档元数据与原文, 供详情页展示。",
)
async def get_document(
        kb_id: str,
        doc_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[KnowledgeDocumentDetailItem]:
    """获取文档

    Args:
        kb_id: 知识库 ID
        doc_id: 文档 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    doc = await service.get_document(current_user_id, kb_id, doc_id)
    return Response.success(data=_to_doc_detail_item(doc))


@router.get(
    path="/{kb_id}/documents/{doc_id}/chunks",
    response_model=Response[ListKnowledgeChunkResponse],
    summary="文档分块列表",
    description="分页返回文档分块(按seq升序), 含检索向量词元视图与分块总数。",
)
async def list_chunks(
        kb_id: str,
        doc_id: str,
        offset: int = Query(default=0, ge=0, description="偏移量(从0开始)"),
        limit: int = Query(
            default=DEFAULT_CHUNK_PAGE_SIZE,
            ge=1,
            le=MAX_CHUNK_PAGE_SIZE,
            description="每页条数",
        ),
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[ListKnowledgeChunkResponse]:
    """列出分块

    Args:
        kb_id: 知识库 ID
        doc_id: 文档 ID
        offset: 偏移量
        limit: 数量上限
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    chunks, total = await service.list_chunks(
        current_user_id, kb_id, doc_id, offset=offset, limit=limit,
    )
    return Response.success(
        data=ListKnowledgeChunkResponse(
            chunks=[_to_chunk_item(chunk) for chunk in chunks],
            total=total,
        )
    )


@router.post(
    path="/{kb_id}/documents/{doc_id}/chunks",
    response_model=Response[CreateKnowledgeChunkResponse],
    summary="新增分块",
    description="为文档追加一个分块, 检索向量由正文自动分词生成。",
)
async def create_chunk(
        kb_id: str,
        doc_id: str,
        request: KnowledgeChunkCreateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[CreateKnowledgeChunkResponse]:
    """创建分块

    Args:
        kb_id: 知识库 ID
        doc_id: 文档 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    chunk = await service.add_chunk(current_user_id, kb_id, doc_id, request.content)
    return Response.success(
        msg="新增分块成功",
        data=CreateKnowledgeChunkResponse(chunk_id=chunk.id, seq=chunk.seq),
    )


@router.post(
    path="/{kb_id}/chunks/{chunk_id}/update",
    response_model=Response[KnowledgeChunkItem],
    summary="编辑分块内容",
    description="更新分块正文, 检索向量随正文重新生成。",
)
async def update_chunk(
        kb_id: str,
        chunk_id: str,
        request: KnowledgeChunkUpdateRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[KnowledgeChunkItem]:
    """更新分块

    Args:
        kb_id: 知识库 ID
        chunk_id: 分块 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    chunk = await service.update_chunk(current_user_id, kb_id, chunk_id, request.content)
    return Response.success(msg="更新分块成功", data=_to_chunk_item(chunk))


@router.post(
    path="/{kb_id}/chunks/{chunk_id}/vector",
    response_model=Response[KnowledgeChunkItem],
    summary="编辑分块检索向量",
    description="以给定词元文本重建检索向量(空串等价清空, 清空后该块不可被检索)。",
)
async def update_chunk_vector(
        kb_id: str,
        chunk_id: str,
        request: KnowledgeChunkVectorRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[KnowledgeChunkItem]:
    """更新分块向量

    Args:
        kb_id: 知识库 ID
        chunk_id: 分块 ID
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    chunk = await service.update_chunk_vector(current_user_id, kb_id, chunk_id, request.vector)
    return Response.success(msg="更新检索向量成功", data=_to_chunk_item(chunk))


@router.post(
    path="/{kb_id}/chunks/{chunk_id}/vector/delete",
    response_model=Response[KnowledgeChunkItem],
    summary="删除分块检索向量",
    description="清空检索向量(置空): 分块保留, 但不再参与检索召回。",
)
async def clear_chunk_vector(
        kb_id: str,
        chunk_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[KnowledgeChunkItem]:
    """清理分块向量

    Args:
        kb_id: 知识库 ID
        chunk_id: 分块 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    chunk = await service.clear_chunk_vector(current_user_id, kb_id, chunk_id)
    return Response.success(msg="已删除检索向量", data=_to_chunk_item(chunk))


@router.post(
    path="/{kb_id}/chunks/{chunk_id}/delete",
    response_model=Response,
    summary="删除分块",
    description="删除单个检索分块, 并同步所属文档的分块计数。",
)
async def delete_chunk(
        kb_id: str,
        chunk_id: str,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    """删除分块

    Args:
        kb_id: 知识库 ID
        chunk_id: 分块 ID
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    await service.delete_chunk(current_user_id, kb_id, chunk_id)
    return Response.success(msg="删除分块成功")


@router.post(
    path="/preview",
    response_model=Response[KnowledgePreviewResponse],
    summary="分段预览",
    description="创建向导中按当前分段/索引配置实时预览分块, 不落库、不调用嵌入模型。",
)
async def preview_chunks(
        request: KnowledgePreviewRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[KnowledgePreviewResponse]:
    """预览分块

    Args:
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    chunks, total, truncated = await service.preview_chunks(
        user_id=current_user_id,
        filename=request.filename,
        content=request.content,
        encoding=request.encoding,
        chunk_mode=request.chunk_mode,
        parent_child_mode=request.parent_child_mode,
        chunk_delimiter=request.chunk_delimiter,
        preprocessing_rules=request.preprocessing_rules,
        chunk_size=request.chunk_size,
        chunk_overlap=request.chunk_overlap,
        index_method=request.index_method,
        limit=request.limit,
    )
    return Response.success(
        data=KnowledgePreviewResponse(
            chunks=[
                KnowledgePreviewChunkItem(
                    seq=chunk.seq,
                    content=chunk.content,
                    parent_content=chunk.parent_content,
                    keywords=chunk.keywords,
                    char_count=len(chunk.content),
                )
                for chunk in chunks
            ],
            total=total,
            truncated=truncated,
        )
    )


@router.post(
    path="/search",
    response_model=Response[KnowledgeSearchResponse],
    summary="知识检索预览",
    description="与Agent会话内search_knowledge_base工具同链路, 供管理页验证召回效果。",
)
async def search_knowledge(
        request: KnowledgeSearchRequest,
        current_user_id: str = Depends(get_current_user_id),
        service: KnowledgeService = Depends(get_knowledge_service),
) -> Response[KnowledgeSearchResponse]:
    """搜索知识

    Args:
        request: 请求对象
        current_user_id: 当前用户 ID
        service: 服务对象
    """
    result = await service.search(
        user_id=current_user_id,
        query=request.query,
        kb_ids=request.kb_ids,
        top_k=request.top_k,
    )
    return Response.success(
        data=KnowledgeSearchResponse(
            hits=[
                KnowledgeSearchHitItem(
                    kb_id=hit.kb_id,
                    kb_name=hit.kb_name,
                    document_id=hit.document_id,
                    document_name=hit.document_name,
                    seq=hit.seq,
                    content=hit.content,
                    rank=hit.rank,
                )
                for hit in result.hits
            ],
            total=result.total,
        )
    )