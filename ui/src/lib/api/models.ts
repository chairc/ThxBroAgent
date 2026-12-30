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

import { del, get, post, put } from "./fetch";
import type {
  AdminLLMModel,
  AdminLLMModelListData,
  AdminLLMModelPayload,
  ChatModelCatalog,
  ClassificationModelData,
  ModelAuditListData,
  ModelProbeResult,
  ModelProviderKind,
  ModelScope,
  ModelTestPayload,
  ModelUsageData,
  ModelUsageGroupBy,
  PersonalLLMModel,
  PersonalLLMModelListData,
  PersonalLLMModelPayload,
} from "./types";

/** 各模型协议的默认接入地址(切换协议且地址为空/仍为预设时自动填充) */
export const MODEL_PROVIDER_PRESETS: Record<ModelProviderKind, string> = {
  openai: "https://api.openai.com/v1",
  anthropic: "https://api.anthropic.com/v1",
  gemini: "https://generativelanguage.googleapis.com/v1beta",
};

/** 支持的模型协议顺序 */
export const MODEL_PROVIDERS: readonly ModelProviderKind[] = ["openai", "anthropic", "gemini"];

/** 模型默认上下文窗口与最大输出 token 默认值 */
export const DEFAULT_MODEL_CONTEXT_WINDOW = 64000;
export const DEFAULT_MODEL_MAX_OUTPUT_TOKENS = 8192;

/**
 * 模型目录 API(用户端)
 *
 * 仅读取聊天可用模型与操作当前登录用户自带的模型; 密钥只写不读,
 * 响应只回 `api_key_hint`. 模型目录为唯一事实源, 管理端接口同样在此封装。
 */
export const modelApi = {
  /** 聊天可用模型(官方含当日配额 + 本人模型 + 默认模型) */
  listChatModels: (): Promise<ChatModelCatalog> => {
    return get<ChatModelCatalog>("/app-config/chat-models");
  },

  /** 我的模型列表 */
  listMyModels: (): Promise<PersonalLLMModelListData> => {
    return get<PersonalLLMModelListData>("/app-config/my-models");
  },

  /** 新建我的模型(归属由后端强制为当前用户) */
  createMyModel: (payload: PersonalLLMModelPayload): Promise<PersonalLLMModel> => {
    return post<PersonalLLMModel>("/app-config/my-models", payload);
  },

  /** 更新我的模型(api_key 留空保持原密钥) */
  updateMyModel: (
    modelId: string,
    payload: PersonalLLMModelPayload,
  ): Promise<PersonalLLMModel> => {
    return put<PersonalLLMModel>(
      `/app-config/my-models/${encodeURIComponent(modelId)}`,
      payload,
    );
  },

  deleteMyModel: (modelId: string): Promise<void> => {
    return del<void>(`/app-config/my-models/${encodeURIComponent(modelId)}`);
  },

  /** 设为我的默认模型(同用户内默认互斥) */
  setMyModelDefault: (modelId: string): Promise<void> => {
    return post<void>(`/app-config/my-models/${encodeURIComponent(modelId)}/default`, {});
  },

  /** 启停我的模型(停用后不出现在聊天选择器) */
  setMyModelEnabled: (modelId: string, enabled: boolean): Promise<void> => {
    return post<void>(
      `/app-config/my-models/${encodeURIComponent(modelId)}/enabled`,
      { enabled },
    );
  },

  /** 探活未落库的模型配置(不会保存) */
  testMyModel: (payload: ModelTestPayload): Promise<ModelProbeResult> => {
    return post<ModelProbeResult>("/app-config/my-models/test", payload);
  },

  // ---------- 管理端 ----------

  /** 模型目录(scope=all 含个人模型所有者信息; 传 page/page_size 时分页) */
  listAdminModels: (
    scope: ModelScope | "all" = "all",
    params?: { page?: number; page_size?: number },
  ): Promise<AdminLLMModelListData> => {
    const query = new URLSearchParams({ scope });
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    return get<AdminLLMModelListData>(`/app-config/models?${query.toString()}`);
  },

  /** 问题分类模型(model=null 表示未配置, 使用主模型派生) */
  getClassificationModel: (): Promise<ClassificationModelData> => {
    return get<ClassificationModelData>("/app-config/models/classification");
  },

  /** 保存问题分类模型(不存在则创建) */
  saveClassificationModel: (payload: AdminLLMModelPayload): Promise<AdminLLMModel> => {
    return put<AdminLLMModel>("/app-config/models/classification", payload);
  },

  /** 重置问题分类模型(回退主模型派生) */
  deleteClassificationModel: (): Promise<void> => {
    return del<void>("/app-config/models/classification");
  },

  /** 新建官方模型 */
  createAdminModel: (payload: AdminLLMModelPayload): Promise<AdminLLMModel> => {
    return post<AdminLLMModel>("/app-config/models", payload);
  },

  /** 更新官方模型(api_key 留空保持原密钥) */
  updateAdminModel: (
    modelId: string,
    payload: AdminLLMModelPayload,
  ): Promise<AdminLLMModel> => {
    return put<AdminLLMModel>(`/app-config/models/${encodeURIComponent(modelId)}`, payload);
  },

  deleteAdminModel: (modelId: string): Promise<void> => {
    return del<void>(`/app-config/models/${encodeURIComponent(modelId)}`);
  },

  setAdminModelEnabled: (modelId: string, enabled: boolean): Promise<void> => {
    return post<void>(`/app-config/models/${encodeURIComponent(modelId)}/enabled`, { enabled });
  },

  setAdminModelDefault: (modelId: string): Promise<void> => {
    return post<void>(`/app-config/models/${encodeURIComponent(modelId)}/default`, {});
  },

  /** 探活未落库的模型配置(管理端编辑抽屉) */
  testAdminModel: (payload: ModelTestPayload): Promise<ModelProbeResult> => {
    return post<ModelProbeResult>("/app-config/models/test", payload);
  },

  /** 立即巡检已保存模型并回写健康状态 */
  probeAdminModel: (modelId: string): Promise<ModelProbeResult> => {
    return post<ModelProbeResult>(
      `/app-config/models/${encodeURIComponent(modelId)}/probe`,
      {},
    );
  },

  /** 用量聚合(from/to 为 YYYY-MM-DD, 含首尾; 传 page/page_size 时分页) */
  getAdminModelUsage: (
    from: string,
    to: string,
    groupBy: ModelUsageGroupBy = "model",
    params?: { page?: number; page_size?: number },
  ): Promise<ModelUsageData> => {
    const query = new URLSearchParams({
      from,
      to,
      group_by: groupBy,
    });
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    return get<ModelUsageData>(`/app-config/models/usage?${query.toString()}`);
  },

  /** 调用审计分页 */
  listAdminModelAudit: (params: {
    from?: string;
    to?: string;
    model_id?: string;
    user_id?: string;
    page?: number;
    page_size?: number;
  } = {}): Promise<ModelAuditListData> => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== "") query.set(key, String(value));
    });
    const suffix = query.toString();
    return get<ModelAuditListData>(
      `/app-config/models/audit${suffix ? `?${suffix}` : ""}`,
    );
  },
};
