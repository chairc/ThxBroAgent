// Copyright 2026 ThxBro Contributors
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

import { get, post } from "./fetch";
import type {
  KnowledgeBase,
  ListKnowledgeBaseData,
  CreateKnowledgeBaseParams,
  CreateKnowledgeBaseData,
  UpdateKnowledgeBaseParams,
  ListKnowledgeDocumentData,
  ImportKnowledgeDocumentParams,
  CreateKnowledgeDocumentData,
  KnowledgeDocumentDetail,
  ListKnowledgeChunkData,
  ListKnowledgeChunkParams,
  KnowledgeChunk,
  CreateKnowledgeChunkParams,
  CreateKnowledgeChunkData,
  UpdateKnowledgeChunkParams,
  UpdateKnowledgeChunkVectorParams,
  KnowledgeSearchParams,
  KnowledgeSearchData,
  KnowledgePreviewParams,
  KnowledgePreviewData,
} from "./types";

/**
 * 知识库模块 API
 *
 * 知识库是"用户私有文档知识容器": 导入文本文档后分块建立FTS索引,
 * Agent会话内经 search_knowledge_base 工具检索召回, 管理页可预览检索效果。
 */
export const knowledgeApi = {
  /**
   * 获取当前用户的知识库列表
   */
  listKnowledgeBases: (): Promise<ListKnowledgeBaseData> => {
    return get<ListKnowledgeBaseData>("/knowledge");
  },

  /**
   * 创建知识库
   */
  createKnowledgeBase: (
    params: CreateKnowledgeBaseParams
  ): Promise<CreateKnowledgeBaseData> => {
    return post<CreateKnowledgeBaseData>("/knowledge", params);
  },

  /**
   * 更新知识库(名称/描述/启停)
   */
  updateKnowledgeBase: (
    kbId: string,
    params: UpdateKnowledgeBaseParams
  ): Promise<KnowledgeBase> => {
    return post<KnowledgeBase>(`/knowledge/${kbId}/update`, params);
  },

  /**
   * 删除知识库(级联删除其全部文档与索引)
   */
  deleteKnowledgeBase: (kbId: string): Promise<void> => {
    return post<void>(`/knowledge/${kbId}/delete`, {});
  },

  /**
   * 获取知识库的文档列表
   */
  listDocuments: (kbId: string): Promise<ListKnowledgeDocumentData> => {
    return get<ListKnowledgeDocumentData>(`/knowledge/${kbId}/documents`);
  },

  /**
   * 导入纯文本文档(服务端分块并建立FTS索引)
   */
  importDocument: (
    kbId: string,
    params: ImportKnowledgeDocumentParams
  ): Promise<CreateKnowledgeDocumentData> => {
    return post<CreateKnowledgeDocumentData>(
      `/knowledge/${kbId}/documents`,
      params
    );
  },

  /**
   * 删除文档(级联删除其索引)
   */
  deleteDocument: (kbId: string, docId: string): Promise<void> => {
    return post<void>(`/knowledge/${kbId}/documents/${docId}/delete`, {});
  },

  /**
   * 获取文档详情(含原文)
   */
  getDocument: (kbId: string, docId: string): Promise<KnowledgeDocumentDetail> => {
    return get<KnowledgeDocumentDetail>(`/knowledge/${kbId}/documents/${docId}`);
  },

  /**
   * 分页获取文档的分块(含检索向量词元视图与总数)
   */
  listChunks: (
    kbId: string,
    docId: string,
    params?: ListKnowledgeChunkParams
  ): Promise<ListKnowledgeChunkData> => {
    return get<ListKnowledgeChunkData>(
      `/knowledge/${kbId}/documents/${docId}/chunks`,
      params
    );
  },

  /**
   * 为文档新增分块(向量由正文自动分词生成)
   */
  createChunk: (
    kbId: string,
    docId: string,
    params: CreateKnowledgeChunkParams
  ): Promise<CreateKnowledgeChunkData> => {
    return post<CreateKnowledgeChunkData>(
      `/knowledge/${kbId}/documents/${docId}/chunks`,
      params
    );
  },

  /**
   * 编辑分块内容(向量随正文重算)
   */
  updateChunk: (
    kbId: string,
    chunkId: string,
    params: UpdateKnowledgeChunkParams
  ): Promise<KnowledgeChunk> => {
    return post<KnowledgeChunk>(
      `/knowledge/${kbId}/chunks/${chunkId}/update`,
      params
    );
  },

  /**
   * 编辑分块检索向量(空串等价清空)
   */
  updateChunkVector: (
    kbId: string,
    chunkId: string,
    params: UpdateKnowledgeChunkVectorParams
  ): Promise<KnowledgeChunk> => {
    return post<KnowledgeChunk>(
      `/knowledge/${kbId}/chunks/${chunkId}/vector`,
      params
    );
  },

  /**
   * 删除分块检索向量(置空, 分块保留但不参与检索)
   */
  clearChunkVector: (kbId: string, chunkId: string): Promise<KnowledgeChunk> => {
    return post<KnowledgeChunk>(
      `/knowledge/${kbId}/chunks/${chunkId}/vector/delete`,
      {}
    );
  },

  /**
   * 删除分块
   */
  deleteChunk: (kbId: string, chunkId: string): Promise<void> => {
    return post<void>(`/knowledge/${kbId}/chunks/${chunkId}/delete`, {});
  },

  /**
   * 分段预览(创建向导中按当前配置实时预览分块, 不落库)
   */
  previewChunks: (
    params: KnowledgePreviewParams
  ): Promise<KnowledgePreviewData> => {
    return post<KnowledgePreviewData>("/knowledge/preview", params);
  },

  /**
   * 知识检索预览(与Agent会话内检索同链路)
   */
  search: (params: KnowledgeSearchParams): Promise<KnowledgeSearchData> => {
    return post<KnowledgeSearchData>("/knowledge/search", params);
  },
};
