import { del, get, post, put } from "./fetch";
import type {
  ChatModelCatalog,
  ModelProbeResult,
  ModelTestPayload,
  PersonalLLMModel,
  PersonalLLMModelListData,
  PersonalLLMModelPayload,
} from "./types";

/**
 * 模型目录 API(用户端)
 *
 * 仅读取聊天可用模型与操作当前登录用户自带的模型; 密钥只写不读,
 * 响应只回 `api_key_hint`. `MODEL_CATALOG_ENABLED=off` 时后端全部 404,
 * 调用方按「功能未开放」降级展示。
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
};
