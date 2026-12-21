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

/**
 * API 统一响应格式
 */
export type ApiResponse<T = unknown> = {
  code: number;
  msg: string;
  data: T | null;
};

/**
 * 会话状态
 */
export type SessionStatus = "pending" | "running" | "waiting" | "completed";

/**
 * S1 Worker派生会话条目(会话详情Worker进度面板聚合展示)
 */
export type WorkerSession = {
  session_id: string;
  title: string;
  status: SessionStatus;
  /** 最新消息摘要(执行进度/最终结论) */
  latest_message: string;
  latest_message_at?: string | null;
  created_at?: string | null;
};

/**
 * Worker派生会话列表响应
 */
export type WorkersData = {
  workers: WorkerSession[];
};

/**
 * 执行状态
 */
export type ExecutionStatus = "pending" | "running" | "completed" | "failed";

/**
 * 工具事件状态
 */
export type ToolEventStatus = "calling" | "called";

/**
 * MCP 传输类型
 */
export type MCPTransport = "stdio" | "sse" | "streamable_http";

// ==================== 模型目录类型 ====================

/** 模型归属范围: official=平台官方(免费开放), personal=用户自带密钥 */
export type ModelScope = "official" | "personal";

/** 模型接入协议 */
export type ModelProviderKind = "openai" | "anthropic" | "gemini";

/** 模型健康状态(unknown=尚未巡检) */
export type ModelHealthStatus = "unknown" | "healthy" | "unhealthy";

/** 视觉能力三态: auto=按模型名推断 */
export type ModelVisionSupport = "auto" | boolean;

/** 模型高级参数(与后端 params 白名单一致) */
export type ModelParams = {
  temperature?: number;
  thinking_mode?: "enabled" | "disabled" | "off";
  reasoning_effort?: "low" | "medium" | "high" | "max" | "xhigh";
  max_retries?: number;
  timeout_seconds?: number;
  max_concurrency?: number;
  /** 积分消耗倍率（0 为免费模型；1 为基准，越大同 token 扣分越多） */
  credit_multiplier?: number;
  /** 缓存 token 权重（0~1；0 表示缓存命中输入不计费；缺省沿用全局配置） */
  cached_token_weight?: number;
  /** 模型目录角色: fast=问题分类; 角色记录不进入问答模型列表 */
  derived_role?: "fast" | "planner" | "vision";
  [key: string]: unknown;
};

/** 个人模型(我的模型) */
export type PersonalLLMModel = {
  id: string;
  display_name: string;
  provider: ModelProviderKind | string;
  base_url: string;
  model_name: string;
  /** 密钥末四位提示串, 完整密钥不出现在响应中 */
  api_key_hint: string | null;
  context_window: number;
  max_output_tokens: number;
  supports_vision: ModelVisionSupport;
  supports_tools: boolean;
  supports_thinking: boolean;
  is_default: boolean;
  enabled: boolean;
  health_status: ModelHealthStatus | string;
  health_checked_at: string | null;
  health_error: string | null;
  params: ModelParams;
  created_at: string | null;
  updated_at: string | null;
};

/** 个人模型新建/更新请求 */
export type PersonalLLMModelPayload = {
  display_name: string;
  provider: ModelProviderKind;
  base_url: string;
  model_name: string;
  /** 留空表示保持原密钥(仅更新时生效) */
  api_key?: string;
  context_window: number;
  max_output_tokens: number;
  supports_vision: ModelVisionSupport;
  supports_tools: boolean;
  supports_thinking: boolean;
  enabled: boolean;
  is_default: boolean;
  params: ModelParams;
};

/** 我的模型列表响应 */
export type PersonalLLMModelListData = {
  models: PersonalLLMModel[];
};

/** 官方模型当日配额与用量 */
export type ChatModelQuota = {
  daily_request_limit: number;
  used_requests: number;
  daily_token_limit: number;
  used_tokens: number;
};

/** 聊天选择器模型项 */
export type ChatModelOption = {
  id: string;
  scope: ModelScope | string;
  display_name: string;
  provider: ModelProviderKind | string;
  model_name: string;
  supports_vision: boolean;
  supports_tools: boolean;
  health_status: ModelHealthStatus | string;
  is_default: boolean;
  /** 积分消耗倍率（0 表示免费模型，缺省按 1 降级） */
  credit_multiplier?: number;
  /** 仅官方模型返回 */
  quota?: ChatModelQuota | null;
};

/** 聊天可用模型目录 */
export type ChatModelCatalog = {
  official: ChatModelOption[];
  personal: ChatModelOption[];
  default_model_id: string | null;
};

/** 模型探活请求(不落库) */
export type ModelTestPayload = {
  /** 编辑已保存模型时传入；密钥留空则复用库中密钥 */
  model_id?: string;
  provider: ModelProviderKind;
  base_url: string;
  model_name: string;
  api_key?: string;
  context_window?: number;
  max_output_tokens?: number;
  supports_vision?: ModelVisionSupport;
  supports_tools?: boolean;
  supports_thinking?: boolean;
  params?: ModelParams;
};

/** 模型探活结果 */
export type ModelProbeResult = {
  success: boolean;
  message: string;
  latency_ms: number;
};

/** 管理端模型目录条目（官方/个人同表，个人条目带所有者信息） */
export type AdminLLMModel = {
  id: string;
  scope: ModelScope | string;
  owner_user_id: string | null;
  owner_username: string | null;
  owner_email: string | null;
  display_name: string;
  provider: string;
  base_url: string;
  model_name: string;
  api_key_hint: string | null;
  context_window: number;
  max_output_tokens: number;
  supports_vision: ModelVisionSupport;
  supports_tools: boolean;
  supports_thinking: boolean;
  is_default: boolean;
  enabled: boolean;
  daily_request_limit: number;
  daily_token_limit: number;
  health_status: ModelHealthStatus | string;
  health_checked_at: string | null;
  health_error: string | null;
  params: ModelParams;
  created_at: string | null;
  updated_at: string | null;
};

/** 管理端官方模型新建/更新请求 */
export type AdminLLMModelPayload = {
  display_name: string;
  provider: ModelProviderKind;
  base_url: string;
  model_name: string;
  /** 留空表示保持原密钥(仅更新时生效) */
  api_key?: string;
  context_window: number;
  max_output_tokens: number;
  supports_vision: ModelVisionSupport;
  supports_tools: boolean;
  supports_thinking: boolean;
  enabled: boolean;
  is_default: boolean;
  daily_request_limit: number;
  daily_token_limit: number;
  params: ModelParams;
};

/** 管理端模型列表响应 */
export type AdminLLMModelListData = {
  models: AdminLLMModel[];
  pagination?: PaginationMeta;
  /** 异常模型数(全量口径) */
  unhealthy_count?: number;
};

/** 问题分类模型响应(model=null 表示未配置, 使用主模型派生) */
export type ClassificationModelData = {
  model: AdminLLMModel | null;
};

/** 用量报表分组维度 */
export type ModelUsageGroupBy = "model" | "user" | "day";

/** 用量聚合行 */
export type ModelUsageRow = {
  key: string;
  label: string;
  request_count: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
};

/** 用量聚合响应 */
export type ModelUsageData = {
  rows: ModelUsageRow[];
  from_date: string;
  to_date: string;
  group_by: ModelUsageGroupBy | string;
  pagination?: PaginationMeta;
};

/** 单条模型调用审计 */
export type ModelAuditItem = {
  id: number | null;
  user_id: string | null;
  model_id: string | null;
  model_name: string;
  scope: string;
  session_id: string | null;
  request_count: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  latency_ms: number;
  status: string;
  error_code: string | null;
  created_at: string | null;
};

/** 调用审计分页响应 */
export type ModelAuditListData = {
  items: ModelAuditItem[];
  total: number;
  page: number;
  page_size: number;
};

/**
 * Agent 通用配置
 */
export type AgentConfig = {
  max_iterations?: number;
  max_retries?: number;
  max_search_results?: number;
  /** 对话提炼为技能模式: off=关闭 / auto=自动判定提示 / manual=仅手动入口 */
  skill_extraction_mode?: 'off' | 'auto' | 'manual';
  [key: string]: unknown;
};

/**
 * 登录方式配置(超级管理员在通用配置中维护)
 */
export type AuthConfig = {
  /** 统一身份认证(OIDC)是否启用 */
  sso_enabled: boolean;
  /** 手机号+密码登录是否启用 */
  phone_login_enabled: boolean;
  /** 邮箱+密码登录是否启用 */
  email_login_enabled?: boolean;
  /** 第三方账号登录总闸是否开启(可选, 旧后端无此字段) */
  third_party_enabled?: boolean;
  registration_enabled?: boolean;
  email_registration_enabled?: boolean;
  third_party_registration_enabled?: boolean;
  third_party_contact_requirement?: 'none' | 'phone' | 'email' | 'phone_or_email';
  /** 已启用的第三方平台(缺省按空数组渲染) */
  third_party?: ThirdPartyProvider[];
};

export type EmailConfig = {
  host: string;
  port: number;
  username: string;
  sender: string;
  use_ssl: boolean;
  use_starttls: boolean;
  has_password: boolean;
};

export type RegistrationMethods = {
  enabled: boolean;
  methods: Array<{ code: 'email' | 'third_party'; display_name: string }>;
  third_party_contact_requirement: 'none' | 'phone' | 'email' | 'phone_or_email';
};

export type RegistrationChallenge = {
  challenge_id: string;
  expires_in: number;
  resend_after: number;
};

/** 第三方登录平台 */
export type ThirdPartyProvider = {
  code: string;
  display_name: string;
  icon_url?: string | null;
};

/** 发起第三方授权的响应 */
export type ThirdPartyAuthorizeResponse = {
  authorize_url: string;
  callback_url: string;
};

/** 第三方登录回调结果 */
export type ThirdPartyLoginResponse = SSOLoginResponse & {
  bound: boolean;
};

/** 第三方绑定回调结果(不签发令牌) */
export type ThirdPartyBindResponse = {
  bound: boolean;
  provider_code: string;
  subject_masked: string;
};

/** 第三方首次登录要求先验证联系方式(不签发令牌、不建号) */
export type ThirdPartyRegistrationRequiredResponse = {
  registration_required: boolean;
  /** 一次性待注册凭据 */
  pending_token: string;
  /** 要求验证的联系方式策略 */
  contact_requirement: 'none' | 'phone' | 'email' | 'phone_or_email';
  /** 待注册凭据有效期(秒) */
  expires_in: number;
};

/** 第三方回调结果(登录 / 绑定 / 需补验证联系方式三态) */
export type ThirdPartyCallbackResult =
  | ThirdPartyLoginResponse
  | ThirdPartyBindResponse
  | ThirdPartyRegistrationRequiredResponse;

/** 第三方首次注册补验证联系方式请求 */
export type ThirdPartyRegistrationChallengeParams = {
  pending_token: string;
  channel: 'email';
  address: string;
};

/** 第三方首次注册补验证并建号请求 */
export type ThirdPartyCompleteRegistrationParams = {
  pending_token: string;
  challenge_id: string;
  address: string;
  verification_code: string;
  username: string;
  password: string;
};

/** 用户已关联的第三方账号 */
export type ThirdPartyBinding = {
  id: string;
  provider_code: string;
  display_name: string;
  icon_url?: string | null;
  username?: string | null;
  avatar?: string | null;
  bound_at?: string | null;
  last_login_at?: string | null;
  subject_masked: string;
};

/** 管理端第三方登录平台配置(不含 secret 明文) */
export type AdminIdentityProvider = {
  id: string;
  code: string;
  display_name: string;
  enabled: boolean;
  sort_order: number;
  icon_url?: string | null;
  client_id: string;
  has_secret: boolean;
  created_at?: string | null;
  updated_at?: string | null;
};

/** 管理端第三方登录平台列表响应 */
export type AdminIdentityProviderListData = {
  providers: AdminIdentityProvider[];
  has_secret: boolean;
};

/** 管理端第三方登录平台连通性测试结果 */
export type AdminIdentityProviderTestResult = {
  reachable: boolean;
  latency_ms?: number | null;
  message: string;
};

/**
 * MCP 服务器列表项（GET 响应）
 */
export type ListMCPServerItem = {
  server_name: string;
  enabled: boolean;
  transport: MCPTransport;
  tools: string[];
};

/**
 * MCP 服务器列表响应
 */
export type MCPServersData = {
  mcp_servers: ListMCPServerItem[];
};

/**
 * MCP 服务器配置（POST 请求体中单个服务器的配置）
 */
export type MCPServerConfig = {
  transport?: MCPTransport;
  enabled?: boolean;
  description?: string | null;
  env?: Record<string, unknown> | null;
  command?: string | null;
  args?: string[] | null;
  url?: string | null;
  headers?: Record<string, unknown> | null;
  [key: string]: unknown;
};

/**
 * MCP 配置（POST 新增 MCP 服务的请求体）
 */
export type MCPConfig = {
  mcpServers: Record<string, MCPServerConfig>;
  [key: string]: unknown;
};

/**
 * A2A 服务器列表项（GET 响应）
 */
export type ListA2AServerItem = {
  id: string;
  name: string;
  description: string;
  input_modes: string[];
  output_modes: string[];
  streaming: boolean;
  push_notifications: boolean;
  enabled: boolean;
};

/**
 * A2A 服务器列表响应
 */
export type A2AServersData = {
  a2a_servers: ListA2AServerItem[];
};

/**
 * 新增 A2A 服务器请求参数
 */
export type CreateA2AServerParams = {
  base_url: string;
};

// ==================== 文件模块类型 ====================

/**
 * 文件信息
 */
export type FileInfo = {
  id: string;
  filename: string;
  filepath: string;
  key: string;
  extension: string;
  content_type: string;
  size: number;
  [key: string]: unknown;
};

/**
 * 文件上传请求参数
 */
export type FileUploadParams = {
  file: File;
  session_id?: string;
};

// ==================== 会话模块类型 ====================

/**
 * 会话信息
 */
export type Session = {
  session_id: string;
  title: string;
  /** 自动化任务id(非空表示该会话由定时/模板任务触发, 前端据此合并展示) */
  automation_task_id?: string | null;
  /** 自动化任务类型(scheduled/template, 区分列表展示图标与标签) */
  automation_task_type?: string | null;
  /** 项目id(非空表示该会话已被用户移入某项目, 前端据此分组展示) */
  project_id?: string | null;
  /** 会话挂载的知识库id白名单(空=全部启用库) */
  kb_ids?: string[];
  latest_message: string;
  latest_message_at: string;
  status: SessionStatus;
  unread_message_count: number;
  [key: string]: unknown;
};

/**
 * 会话列表响应
 */
export type SessionsData = {
  sessions: Session[];
};

/**
 * 创建会话请求参数
 */
export type CreateSessionParams = {
  title?: string;
  [key: string]: unknown;
};

/**
 * 批量删除会话请求参数(按自动化任务id删除关联会话)
 */
export type BatchDeleteSessionsParams = {
  automation_task_id: string;
};

/**
 * 批量删除会话响应
 */
export type BatchDeleteSessionsData = {
  deleted_count: number;
};

// ==================== 项目模块类型 ====================

/**
 * 项目(会话分组容器)
 */
export type Project = {
  project_id: string;
  name: string;
  description: string;
  created_at?: string | null;
  updated_at?: string | null;
};

/**
 * 项目列表响应
 */
export type ListProjectData = {
  projects: Project[];
};

/**
 * 创建项目请求参数
 */
export type CreateProjectParams = {
  name: string;
  description?: string;
};

/**
 * 创建项目响应
 */
export type CreateProjectData = {
  project_id: string;
};

/**
 * 会话归属调整请求参数(project_id为null表示移出项目)
 */
export type AssignSessionParams = {
  session_id: string;
  project_id: string | null;
};

// ==================== 知识库模块类型 ====================

/**
 * 知识库(用户私有文档知识容器)
 */
export type KnowledgeBase = {
  kb_id: string;
  name: string;
  description: string;
  icon: string;
  scope: string;
  enabled: boolean;
  chunk_mode: string;
  parent_child_mode: string;
  chunk_delimiter: string;
  preprocessing_rules: string[];
  index_method: string;
  retrieval_mode: string;
  /** Ollama 嵌入服务地址(空=全局默认) */
  embedding_base_url: string;
  embedding_model: string;
  embedding_dim: number;
  similarity_threshold: number;
  top_k: number;
  rerank_model: string;
  chunk_size: number;
  chunk_overlap: number;
  created_at?: string | null;
  updated_at?: string | null;
};

/**
 * 知识库列表响应
 */
export type ListKnowledgeBaseData = {
  knowledge_bases: KnowledgeBase[];
};

/**
 * 创建知识库请求参数
 */
export type CreateKnowledgeBaseParams = {
  name: string;
  description?: string;
  icon?: string;
  chunk_mode?: string;
  parent_child_mode?: string;
  chunk_delimiter?: string;
  preprocessing_rules?: string[];
  chunk_size?: number;
  chunk_overlap?: number;
  index_method?: string;
  retrieval_mode?: string;
  embedding_base_url?: string;
  embedding_model?: string;
  embedding_dim?: number;
  similarity_threshold?: number;
  top_k?: number;
  rerank_model?: string;
};

/**
 * 创建知识库响应
 */
export type CreateKnowledgeBaseData = {
  kb_id: string;
};

/**
 * 更新知识库请求参数(仅更新显式传入字段)
 */
export type UpdateKnowledgeBaseParams = {
  name?: string;
  description?: string;
  icon?: string;
  enabled?: boolean;
  chunk_mode?: string;
  parent_child_mode?: string;
  chunk_delimiter?: string;
  preprocessing_rules?: string[];
  chunk_size?: number;
  chunk_overlap?: number;
  index_method?: string;
  retrieval_mode?: string;
  embedding_base_url?: string;
  embedding_model?: string;
  embedding_dim?: number;
  similarity_threshold?: number;
  top_k?: number;
  rerank_model?: string;
};

/**
 * 分段预览请求参数(创建向导实时预览, 不落库)
 */
export type KnowledgePreviewParams = {
  filename?: string;
  content: string;
  encoding?: "text" | "base64";
  chunk_mode?: string;
  parent_child_mode?: string;
  chunk_delimiter?: string;
  preprocessing_rules?: string[];
  chunk_size?: number;
  chunk_overlap?: number;
  index_method?: string;
  limit?: number;
};

/**
 * 预览分块条目
 */
export type KnowledgePreviewChunk = {
  seq: number;
  content: string;
  parent_content?: string | null;
  keywords?: string[] | null;
  char_count: number;
};

/**
 * 分段预览响应
 */
export type KnowledgePreviewData = {
  chunks: KnowledgePreviewChunk[];
  total: number;
  truncated: boolean;
};

/**
 * 知识文档条目
 */
export type KnowledgeDocument = {
  doc_id: string;
  filename: string;
  char_count: number;
  chunk_count: number;
  status: string;
  created_at?: string | null;
};

/**
 * 知识文档列表响应
 */
export type ListKnowledgeDocumentData = {
  documents: KnowledgeDocument[];
};

/**
 * 导入文档请求参数
 * encoding=text: content为纯文本(文本类格式);
 * encoding=base64: content为二进制文件(PDF/DOCX/XLSX/PPTX)的base64, 服务端抽取文本。
 */
export type ImportKnowledgeDocumentParams = {
  filename: string;
  content: string;
  encoding?: "text" | "base64";
};

/**
 * 导入文档响应
 */
export type CreateKnowledgeDocumentData = {
  doc_id: string;
  chunk_count: number;
};

/**
 * 知识文档详情(含原文, 供详情页展示)
 */
export type KnowledgeDocumentDetail = {
  doc_id: string;
  filename: string;
  content: string;
  char_count: number;
  chunk_count: number;
  status: string;
  created_at?: string | null;
};

/**
 * 知识分块条目(含检索向量词元视图)
 */
export type KnowledgeChunk = {
  chunk_id: string;
  document_id: string;
  kb_id: string;
  seq: number;
  content: string;
  char_count: number;
  /** 检索向量词元(空格分隔); null=未建立向量(不可被检索) */
  search_vector: string | null;
};

/**
 * 文档分块列表响应(分页)
 */
export type ListKnowledgeChunkData = {
  chunks: KnowledgeChunk[];
  total: number;
};

/**
 * 文档分块分页查询参数
 */
export type ListKnowledgeChunkParams = {
  offset?: number;
  limit?: number;
};

/**
 * 新增分块请求参数
 */
export type CreateKnowledgeChunkParams = {
  content: string;
};

/**
 * 新增分块响应
 */
export type CreateKnowledgeChunkData = {
  chunk_id: string;
  seq: number;
};

/**
 * 编辑分块内容请求参数
 */
export type UpdateKnowledgeChunkParams = {
  content: string;
};

/**
 * 编辑分块检索向量请求参数(空串等价清空)
 */
export type UpdateKnowledgeChunkVectorParams = {
  vector: string;
};

/**
 * 知识检索命中项
 */
export type KnowledgeSearchHit = {
  kb_id: string;
  kb_name: string;
  document_id: string;
  document_name: string;
  seq: number;
  content: string;
  rank: number;
};

/**
 * 知识检索请求参数
 */
export type KnowledgeSearchParams = {
  query: string;
  kb_ids?: string[] | null;
  top_k?: number;
};

/**
 * 知识检索响应
 */
export type KnowledgeSearchData = {
  hits: KnowledgeSearchHit[];
  total: number;
};

/**
 * 聊天消息
 *
 * is_streaming: 流式delta标记，true 表示该消息为流式输出的增量chunk，
 *               仅前端累积显示，不持久化DB。仅 summarize() 流式输出会产生此标记。
 * is_final: 最终答案标记，true 表示该消息为会话最终答案（summarize 输出）。
 *           is_final=true 时前端用完整内容替换之前的流式delta累积。
 * is_thinking: 思考过程标记，true 表示该消息为 LLM 思考内容(reasoning_content)的流式增量。
 *              配合 is_streaming=true 仅前端累积显示（不持久化DB），路由到「思考中」区域展示。
 *              思考增量与最终答案增量按 is_thinking 分组聚合，互不合并。
 */
export type ChatMessage = {
  role: "user" | "assistant" | "system";
  message: string;
  attachments?: Array<{
    file_id: string;
    filename: string;
    [key: string]: unknown;
  }>;
  is_streaming?: boolean;
  is_final?: boolean;
  is_thinking?: boolean;
  /** 心跳/软警告标志: 后端长任务进度心跳(is_streaming=true, SSE-only),
   *  前端按此标志过滤不渲染为对话气泡(替代文案前缀匹配,防契约漂移) */
  is_heartbeat?: boolean;
  /** ask_user提问标记: True表示该消息是提问文本,豁免执行期中间正文收纳,
   *  始终显示在主时间线(提问需用户回答) */
  is_ask?: boolean;
  /** 反问候选答案(只增不改): 空/缺失表示模型未提供, 前端按原正文渲染 */
  ask_options?: string[];
  /** U4 群聊身份: 产出该消息的 Bot(普通会话为空,前端按现状渲染) */
  bot_id?: string;
  bot_name?: string;
  bot_avatar_url?: string | null;
  /** 成员执行状态: completed/failed;failed 时前端渲染明确失败态 */
  bot_status?: string | null;
  /** 失败原因(bot_status=failed 时非空,必须展示给用户) */
  bot_error?: string | null;
  /** 本轮使用的模型(U11: 消息气泡模型徽标; 历史/旧数据为空) */
  model_id?: string;
  model_name?: string;
  model_scope?: string;
  [key: string]: unknown;
};

/**
 * 聊天请求参数
 * message 为空时用于流式拉取未完成任务的事件列表
 */
export type ChatParams = {
  message?: string;
  attachments?: string[];
  /** 会话级本地节点审批模式(W2, auto/confirm/readonly, 缺省=节点面板默认) */
  local_approval_mode?: string;
  /** 会话级工作空间(节点授权目录子集, 节点侧取交集只收紧) */
  local_workspace_dirs?: string[];
  /** 本轮显式选择的技能ID(/ 调用, 仅本轮上下文, 不自动安装) */
  skill_ids?: string[];
  /** 本轮显式选择的模型ID(缺省由后端按个人默认→官方默认解析) */
  model_id?: string;
  [key: string]: unknown;
};

/** 当前用户本地节点状态(W2: 会话工作空间/权限下拉数据源) */
export type LocalNodeInfo = {
  online: boolean;
  node_id?: string;
  hostname?: string;
  authorized_dirs: string[];
  /** 连接器面板审批模式(AA): 会话权限选项不可宽于此值 */
  node_approval_mode?: string;
};

/**
 * 会话详情（含事件列表，与 chat 流式响应格式一致）
 */
export type SessionDetail = Session & {
  events?: SSEEventData[];
  /** 沙箱ID: 非空表示沙箱仍存在(TTL内),前端据此显示VNC远程桌面入口 */
  sandbox_id?: string;
  /** 会话级本地作用域(W2, 最近一轮生效值, Redis权威源; 缺省=节点面板默认):
   *  供localStorage丢失时回填会话UI, 防止执行范围静默扩大 */
  local_approval_mode?: string;
  local_workspace_dirs?: string[];
};

/**
 * S2复盘聚合视图: 轮次→步骤→工具调用的时间线聚合(管理端审计)
 */
export type ReplayToolCall = {
  tool_name: string;
  status: string;
  parallel_batch?: number | null;
  success?: boolean | null;
};

export type ReplayStepGroup = {
  step_id: string;
  description: string;
  status: string;
  started_at?: string | null;
  ended_at?: string | null;
  tools: ReplayToolCall[];
  tool_call_count: number;
};

export type ReplayRound = {
  round_index: number;
  user_message: string;
  started_at?: string | null;
  ended_at?: string | null;
  duration_seconds: number;
  plan_title: string;
  plan_steps_count: number;
  steps: ReplayStepGroup[];
  ungrouped_tools: ReplayToolCall[];
  final_reply: string;
  ask_message: string;
  error_summary: string;
  wait_handles: number;
  thinking_event_count: number;
  heartbeat_event_count: number;
  other_event_counts: Record<string, number>;
  event_count: number;
};

export type ReplayView = {
  total_events: number;
  grouped_events: number;
  rounds: ReplayRound[];
  preamble_event_count: number;
};

/**
 * 计划步骤
 */
export type PlanStep = {
  id: string;
  description: string;
  status: ExecutionStatus;
  [key: string]: unknown;
};

/**
 * 计划事件
 */
export type PlanEvent = {
  steps: PlanStep[];
  [key: string]: unknown;
};

/**
 * 步骤事件
 */
export type StepEvent = {
  id: string;
  status: ExecutionStatus;
  description: string;
  /** 步骤执行进度(0-100),后端按工具调用计数估算,0=未上报,100=完成 */
  progress?: number;
  /** 步骤执行期间的动作说明(is_final=false的中间正文收纳至此,不刷主时间线);
   *  toolIndex=收纳时刻已完成的工具数,渲染时说明显示在对应工具块上方 */
  notes?: { text: string; toolIndex: number }[];
  [key: string]: unknown;
};

/**
 * 工具调用事件
 *
 * is_streaming: Shell 输出流式增量标记，true 表示该事件为命令执行期间的中间轮询输出，
 *               仅前端累积显示（不持久化DB）。相同 tool_call_id 的 streaming 事件 console 累积 append，
 *               CALLED 事件 console replace 为完整输出。
 */
export type ToolEvent = {
  name: string;
  function: string;
  args: Record<string, unknown>;
  content?: unknown;
  /** 工具执行成败(AQ: 后端透传function_result.success; 无结果工具/旧事件缺省) */
  success?: boolean | null;
  status?: ToolEventStatus;
  is_streaming?: boolean;
  [key: string]: unknown;
};

/**
 * SSE 事件类型
 */
export type SSEEventType =
  | "message"
  | "title"
  | "plan"
  | "step"
  | "tool"
  | "wait"
  | "done"
  | "error"
  | "file"
  | "skill"
  | "skill_suggestion"
  | "queued";

/**
 * 文件同步状态(后端File.sync_status)
 * - SYNCED: 已就绪可下载(旧数据缺省视为该状态)
 * - SYNCING: 后台上传中
 * - PENDING: 等待重试(退避轮次耗尽挂起)
 * - FAILED / LOST: 失败/已随沙箱回收(不可下载)
 */
export type FileSyncStatus = "SYNCED" | "SYNCING" | "PENDING" | "FAILED" | "LOST";

/**
 * file 事件载荷(文件同步状态实时推送)
 */
export type FileEventPayload = {
  event_id?: string;
  file: SessionFile;
  status: "discovered" | "synced" | "lost";
};

/**
 * wait 事件载荷（U2 等待原因可见化，契约只增不改）
 *
 * async_handles 非空 = 等待后台异步任务回流（用户无需回复）；
 * 为空 = 等待用户输入（提问/确认），与旧载荷语义一致。
 */
export type WaitEventPayload = {
  event_id?: string;
  created_at?: number;
  async_handles?: Array<{ task_id?: string; tool_name?: string }>;
  [key: string]: unknown;
};

/**
 * completion_check 事件载荷（U3 完成核对 warn 模式，仅在存在未完成项时下发）
 *
 * 只提示不阻断：任务是否完成仍由后端原逻辑决定。
 */
export type CompletionCheckEventPayload = {
  event_id?: string;
  created_at?: number;
  blockers?: Array<{ kind?: string; text?: string; jump?: string }>;
  mode?: string;
};

/**
 * queued 事件载荷(P1-3 同会话排队)
 *
 * position=1 表示下一个执行; pending=该会话排队总数(含本条)。
 */
export type QueuedEventPayload = {
  event_id?: string;
  created_at?: number;
  queue_id: string;
  status: "queued" | "dispatching" | "canceled" | "expired" | "failed";
  position?: number;
  pending?: number;
  preview?: string;
};

/**
 * SSE 事件数据
 */
export type SSEEventData =
  | { type: "message"; data: ChatMessage }
  | { type: "title"; data: { title: string } }
  | { type: "plan"; data: PlanEvent }
  | { type: "step"; data: StepEvent }
  | { type: "tool"; data: ToolEvent }
  | { type: "wait"; data: WaitEventPayload }
  /** 完成核对(后端 CompletionCheckEvent, 仅在开启 warn 且有未完成项时下发) */
  | { type: "completion_check"; data: CompletionCheckEventPayload }
  | { type: "done"; data: Record<string, unknown> }
  | { type: "error"; data: { error: string } }
  | { type: "file"; data: FileEventPayload }
  /** 本轮提问使用的技能回执(后端 SkillEvent), 用于在用户气泡内打标 */
  | { type: "skill"; data: { skills: string[] } }
  /** 本轮回答值得提炼为技能的建议(后端轻量LLM判定, 仅复杂任务可能下发) */
  | { type: "skill_suggestion"; data: Record<string, unknown> }
  /** P1-3 排队回执(消息已入队, 本轮不会立即执行) */
  | { type: "queued"; data: QueuedEventPayload };

/**
 * SSE 事件处理器
 */
export type SSEEventHandler = (event: SSEEventData) => void;

/**
 * 会话文件信息
 */
export type SessionFile = {
  id: string;
  filename: string;
  filepath: string;
  key: string;
  extension: string;
  content_type: string;
  size: number;
  /** 同步状态(旧数据缺省按SYNCED渲染) */
  sync_status?: FileSyncStatus;
  /** 来源语义: attachment(附件声明) | scan(扫描发现) | skill */
  source?: string;
  /** 交付物语义: false=过程文件(列表折叠展示) */
  is_final?: boolean;
  /** 最近一次同步失败原因(LOST/FAILED时提示) */
  last_error?: string;
  [key: string]: unknown;
};

/**
 * 查看文件内容请求参数
 */
export type ViewFileParams = {
  filepath: string;
  [key: string]: unknown;
};

/**
 * 查看 Shell 输出请求参数
 */
export type ViewShellParams = {
  shell_session_id: string;
  [key: string]: unknown;
};

// ==================== 任务账本(助理层P0) ====================

/**
 * 账本子任务条目: Worker 派生会话的轻量投影
 */
export type TaskLedgerWorkerItem = {
  session_id: string;
  title: string;
  status: SessionStatus;
  latest_message: string;
  latest_message_at: string | null;
};

/**
 * 账本父任务的子任务收敛视图
 *
 * 计数按全部子任务统计, items 只截断展示前若干条;
 * state 取最需要关注的一档: waiting > running > completed。
 */
export type TaskLedgerWorkers = {
  total: number;
  running: number;
  waiting: number;
  pending: number;
  completed: number;
  state: SessionStatus;
  items: TaskLedgerWorkerItem[];
};

/**
 * 账本条目: 一个会话即一个任务(进行中或最近完成)
 */
export type TaskLedgerItem = {
  session_id: string;
  title: string;
  status: SessionStatus;
  /** 最新消息摘要 */
  latest_message: string;
  latest_message_at: string | null;
  updated_at: string | null;
  project_id: string | null;
  project_name: string | null;
  bot_id: string | null;
  automation_task_id: string | null;
  unread_message_count: number;
  /** 产物数量 */
  file_count: number;
  /** 本轮等待原因(开关关闭或无原因时不下发) */
  wait_reason?: string;
  /** 本轮失败摘要(开关关闭或未失败时不下发) */
  failure_summary?: string;
  /** P1-2 线索来源: manual/worker/bot/automation/fork(开关关闭时不下发) */
  origin?: string;
  /** 来源文案, 与左栏任务类型共用一套标签 */
  origin_label?: string;
  /** 可回跳的来源会话(仅子任务与分叉下发) */
  origin_from_session_id?: string;
  /** 子任务收敛视图(开关关闭时不下发) */
  workers?: TaskLedgerWorkers;
};

/**
 * 工作产物: 会话内的最终交付文件(不含内部路径)
 */
export type TaskLedgerArtifact = {
  file_id: string;
  filename: string;
  extension: string;
  mime_type: string;
  size: number;
  sync_status: string;
  session_id: string;
  session_title: string;
  session_time: string | null;
};

/**
 * 任务账本计数
 */
export type TaskLedgerCounts = {
  /** 未结束任务总数 = running + waiting + pending */
  active: number;
  running: number;
  waiting: number;
  pending: number;
  recent: number;
  artifacts: number;
  sessions_scanned: number;
};

/**
 * 任务账本响应
 */
export type TaskLedgerData = {
  running: TaskLedgerItem[];
  recent: TaskLedgerItem[];
  artifacts: TaskLedgerArtifact[];
  counts: TaskLedgerCounts;
};

/**
 * 任务账本查询参数
 */
export type TaskLedgerParams = {
  recent?: number;
  artifacts?: number;
};

// ==================== 深度研究模块类型 ====================

/**
 * 单条研究洞察（与后端 ResearchInsight 对齐）
 */
export type ResearchInsight = {
  content: string;
  source_url: string;
  source_title: string;
  relevance_score: number;
  [key: string]: unknown;
};

/**
 * 研究总结（与后端 ResearchSummary 对齐）
 * - key_findings: relevance_score >= 0.8 的核心发现
 * - additional_findings: 0.5 <= score < 0.8 的补充发现
 * - supplementary: score < 0.5 的参考信息
 */
export type ResearchSummary = {
  query: string;
  key_findings: ResearchInsight[];
  additional_findings: ResearchInsight[];
  supplementary: ResearchInsight[];
  follow_up_queries: string[];
  total_sources: number;
  [key: string]: unknown;
};

/**
 * 深度研究工具事件 content（与后端 DeepResearchToolContent 对齐）
 */
export type DeepResearchToolContent = {
  summary: ResearchSummary;
  [key: string]: unknown;
};

// ==================== 认证模块类型 ====================

export type UserRole = "super_admin" | "admin" | "user";

/** 用户在某组织内的角色摘要 */
export type OrganizationRoleBrief = {
  role_id: string;
  key: string;
  name: string;
};

/** 用户已加入组织的访问摘要 */
export type OrganizationAccess = {
  org_id: string;
  name: string;
  slug: string;
  status: string;
  roles: OrganizationRoleBrief[];
  /** 组织作用域有效权限码 */
  permissions: string[];
  is_owner: boolean;
  /** 是否可管理该组织(owner/admin) */
  is_manager: boolean;
};

/** 用户访问摘要(切换组织接口返回) */
export type UserAccess = {
  permissions: string[];
  organizations: OrganizationAccess[];
  active_org_id: string | null;
};

export type User = {
  user_id: string;
  username: string;
  phone: string;
  role: UserRole;
  is_active: boolean;
  display_name?: string | null;
  avatar?: string | null;
  email?: string | null;
  created_at?: string;
  /** 平台作用域有效权限码 */
  permissions?: string[];
  /** 已加入组织摘要 */
  organizations?: OrganizationAccess[];
  /** 当前选中的组织ID */
  active_org_id?: string | null;
};

/** SSO配置响应(后端 /auth/sso/config 返回) */
export type SSOConfigResponse = {
  authorize_url: string;
  callback_url: string;
  logout_url: string;
};

/** SSO回调请求参数(前端将 OIDC 授权码发送到后端) */
export type SSOCallbackParams = {
  code: string;
  /** OIDC 登录状态(防 CSRF,一次性校验) */
  state?: string;
  /** 已忽略: 回调地址以服务端 state 绑定值为准 */
  redirect_uri?: string;
};

/** 手机号+密码登录请求参数 */
export type PasswordLoginParams = {
  phone: string;
  password: string;
};

/** SSO登录响应(后端 /auth/sso/callback 返回) */
export type SSOLoginResponse = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user_id: string;
  username: string;
  role: string;
  display_name?: string | null;
  avatar?: string | null;
};

export type RefreshTokenParams = {
  refresh_token: string;
};

export type RefreshTokenResponse = {
  access_token: string;
  refresh_token: string;
  token_type: string;
};

// ==================== 自助账号注销与恢复 ====================

/** 注销再验证方式 */
export type AccountDeletionVerificationType = "password" | "email";

/**
 * 注销影响预览(当前用户视角)
 *
 * 资产字段复用管理端影响面口径; 不含联系方式等敏感值。
 */
export type AccountDeletionPreview = {
  user_id: string;
  username: string;
  display_name: string | null;
  role: UserRole;
  /** 是否已受理注销(冻结中) */
  is_pending_deletion: boolean;
  deletion_requested_at: string | null;
  deletion_due_at: string | null;
  /** 恢复期天数 */
  grace_days: number;
  /** 可用再验证方式(password / email) */
  verification_methods: string[];
  /** 是否绑定了第三方身份 */
  has_third_party_identity: boolean;
  assets: AdminAssetImpact;
};

/** 注销受理结果 */
export type AccountDeletionAccepted = {
  accepted: boolean;
  deletion_requested_at: string;
  deletion_due_at: string;
};

/** 注销受理请求 */
export type AccountDeletionRequestParams = {
  verification_type: AccountDeletionVerificationType;
  password?: string;
  challenge_id?: string;
  verification_code?: string;
};

/** 恢复期取消注销请求 */
export type AccountDeletionCancelParams = AccountDeletionRequestParams & {
  /** 已验证邮箱或用户名 */
  identifier: string;
};

/** 管理端待注销账户(脱敏) */
export type AdminPendingDeletionUser = {
  user_id: string;
  username_masked: string;
  display_name_masked: string;
  deletion_requested_at: string | null;
  deletion_due_at: string | null;
  cleanup_attempts: number;
};

/** 管理端待注销账户列表响应 */
export type AdminPendingDeletionListData = {
  users: AdminPendingDeletionUser[];
};

// ==================== 自动化任务模块类型 ====================

/**
 * 调度策略类型
 */
export type ScheduleType =
  | "once"
  | "daily"
  | "weekly"
  | "monthly"
  | "cron"
  | "webhook"
  | "mcp_event";

/**
 * 任务类型(执行记录关联)
 */
export type AutomationTaskType = "scheduled" | "template";

/**
 * 任务触发方式
 */
export type TriggerType = "schedule" | "manual" | "webhook" | "mcp_event";

/**
 * 任务执行状态
 */
export type TaskExecutionStatus = "running" | "success" | "failed" | "waiting";

/**
 * 定时任务执行环境(S4)
 */
export type TaskExecutionEnv = "auto" | "local_node";

/**
 * 定时任务
 */
export type ScheduledTask = {
  task_id: string;
  name: string;
  message: string;
  attachments: string[];
  schedule_type: ScheduleType;
  time_of_day: string;
  weekdays: number[];
  day_of_month: number | null;
  run_at: string | null;
  cron_expression: string | null;
  timezone: string;
  execution_env: TaskExecutionEnv;
  enabled: boolean;
  /** Q4事件触发: 仅webhook类型返回(属主可见,用于调用方配置HMAC签名) */
  webhook_secret: string | null;
  webhook_url: string | null;
  /** Q4-B3事件直通: 仅事件类型返回(直通会话ID,空=每次触发新建会话) */
  webhook_direct_session_id: string | null;
  /** Q4事件过滤: 静默时段(HH:MM,成对出现,空=不启用) */
  quiet_hours_start: string | null;
  quiet_hours_end: string | null;
  /** Q4事件过滤: webhook来源IP白名单(CIDR,空=不限制) */
  webhook_allowed_cidrs: string[];
  /** Q4 MCP事件订阅: 服务名/通知方法白名单/载荷关键词 */
  mcp_server_name: string | null;
  mcp_event_methods: string[];
  mcp_event_keyword: string | null;
  /** Q5例程绑定: 绑定例程ID(空=普通静态指令任务) */
  routine_id: string | null;
  next_run_at: string | null;
  last_run_at: string | null;
  created_at: string | null;
  updated_at: string | null;
  [key: string]: unknown;
};

/**
 * 定时任务列表响应
 */
export type ListScheduledTaskData = {
  tasks: ScheduledTask[];
};

/**
 * 创建定时任务请求
 */
export type CreateScheduledTaskParams = {
  name: string;
  message: string;
  attachments?: string[];
  schedule_type: ScheduleType;
  time_of_day?: string;
  weekdays?: number[];
  day_of_month?: number | null;
  run_at?: string | null;
  cron_expression?: string | null;
  timezone?: string;
  execution_env?: TaskExecutionEnv;
  enabled?: boolean;
  /** Q4-B3事件直通: 仅事件类型生效(触发事件注入该既有会话续接,空=新建会话) */
  webhook_direct_session_id?: string | null;
  /** Q4事件过滤: 静默时段(HH:MM,需同时设置或同时留空) */
  quiet_hours_start?: string | null;
  quiet_hours_end?: string | null;
  /** Q4事件过滤: webhook来源IP白名单(CIDR,空=不限制) */
  webhook_allowed_cidrs?: string[];
  /** Q4 MCP事件订阅: 订阅服务名(mcp_event必填,需与MCP配置名一致) */
  mcp_server_name?: string | null;
  /** Q4 MCP事件订阅: 通知方法白名单(空=该服务全部通知) */
  mcp_event_methods?: string[];
  /** Q4 MCP事件订阅: 载荷关键词过滤(空=不限制) */
  mcp_event_keyword?: string | null;
  /** Q5例程绑定: 触发时以例程模板渲染替代静态指令(空=普通任务) */
  routine_id?: string | null;
};

/**
 * 更新定时任务请求(全字段可选)
 */
export type UpdateScheduledTaskParams = Partial<CreateScheduledTaskParams>;

/**
 * Q5例程参数槽位
 */
export type RoutineSlot = {
  name: string;
  description: string;
  default_value: string;
};

/**
 * Q5例程(会话轨迹固化为可调度任务模板)
 */
export type Routine = {
  routine_id: string;
  name: string;
  description: string;
  template: string;
  slots: RoutineSlot[];
  steps_digest: string;
  source_session_id: string | null;
  enabled: boolean;
  version: number;
  task_binding_count: number;
  created_at: string | null;
  updated_at: string | null;
};

/**
 * 例程列表响应
 */
export type ListRoutineData = {
  routines: Routine[];
};

/**
 * 从会话蒸馏创建例程请求
 */
export type CreateRoutineFromSessionParams = {
  session_id: string;
  name: string;
};

/**
 * 更新例程请求(全字段可选)
 */
export type UpdateRoutineParams = {
  name?: string;
  description?: string;
  template?: string;
  slots?: RoutineSlot[];
  enabled?: boolean;
};

/**
 * 模板任务
 */
export type TemplateTask = {
  task_id: string;
  name: string;
  description: string;
  message: string;
  attachments: string[];
  last_triggered_at: string | null;
  created_at: string | null;
  updated_at: string | null;
  [key: string]: unknown;
};

/**
 * 模板任务列表响应
 */
export type ListTemplateTaskData = {
  tasks: TemplateTask[];
};

/**
 * 创建模板任务请求
 */
export type CreateTemplateTaskParams = {
  name: string;
  message: string;
  attachments?: string[];
  description?: string;
};

/**
 * 更新模板任务请求
 */
export type UpdateTemplateTaskParams = Partial<CreateTemplateTaskParams>;

/**
 * 触发模板任务请求
 */
export type TriggerTemplateTaskParams = {
  message_override?: string | null;
  attachments_override?: string[] | null;
};

/**
 * 任务执行记录
 */
export type TaskExecution = {
  execution_id: string;
  task_id: string;
  task_type: AutomationTaskType;
  task_name: string;
  session_id: string | null;
  trigger_type: TriggerType;
  status: TaskExecutionStatus;
  message_snapshot: string;
  attachments_snapshot: string[];
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string | null;
  [key: string]: unknown;
};

/**
 * 执行历史分页元数据
 */
export type ExecutionPaginationMeta = {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
};

/**
 * 执行历史列表响应
 */
export type ListTaskExecutionData = {
  executions: TaskExecution[];
  pagination?: ExecutionPaginationMeta | null;
};

/**
 * 创建任务响应
 */
export type CreateTaskData = {
  task_id: string;
};

/**
 * 触发任务响应
 */
export type TriggerTaskData = {
  execution_id: string;
  session_id: string | null;
  status: string;
};

// ==================== 系统管理模块类型 ====================

/**
 * 管理端用户列表项
 */
export type AdminUser = {
  user_id: string;
  username: string;
  phone: string;
  role: UserRole;
  /** 角色显示名(来自角色表,可在角色管理中改名) */
  role_name?: string | null;
  is_active: boolean;
  display_name?: string | null;
  avatar?: string | null;
  email?: string | null;
  created_at?: string;
  /** 已授权平台MCP数量 */
  mcp_count?: number;
  /** 已授权平台A2A数量 */
  a2a_count?: number;
  /** 所属组织数量(组织/RBAC 开启后返回) */
  org_count?: number;
  /** 生效订阅计划(订阅计划开启后返回) */
  plan_key?: string | null;
  /** 生效订阅计划名称(无订阅为 null) */
  plan_name?: string | null;
};

/**
 * 分页元数据
 */
export type PaginationMeta = {
  /** 当前页码(从1开始) */
  page: number;
  /** 每页数量 */
  page_size: number;
  /** 总记录数 */
  total: number;
  /** 总页数 */
  total_pages: number;
};

/**
 * 用户列表请求参数
 */
export type ListUsersParams = {
  /** 页码(从1开始,默认1) */
  page?: number;
  /** 每页数量(1-100,默认20) */
  page_size?: number;
  /** 按MCP服务名筛选(仅展示已授权该MCP的用户) */
  mcp_server?: string;
  /** 按A2A服务ID筛选(仅展示已授权该A2A的用户) */
  a2a_server?: string;
  /** 按角色筛选(super_admin/admin/user) */
  role?: string;
  /** 按用户名/手机号/显示名模糊搜索 */
  search?: string;
};

export type AdminUserListData = {
  users: AdminUser[];
  /** 分页元数据 */
  pagination?: PaginationMeta;
};

// ==================== 组织 / 角色 / 权限 / 计划 ====================

/** 组织状态 */
export type AdminOrganizationStatus = "active" | "archived";

/** 组织列表项 */
export type AdminOrganization = {
  org_id: string;
  slug: string;
  name: string;
  description: string;
  owner_user_id: string;
  owner_username?: string | null;
  status: AdminOrganizationStatus;
  member_count: number;
  /** 组织订阅计划(无订阅为 null) */
  plan_key?: string | null;
  /** 组织订阅计划名称(无订阅为 null) */
  plan_name?: string | null;
  created_at?: string | null;
};

/** 组织列表响应 */
export type AdminOrganizationListData = {
  organizations: AdminOrganization[];
  pagination: PaginationMeta;
};

/** 组织内角色摘要 */
export type AdminOrgRoleBrief = {
  role_id: string;
  key: string;
  name: string;
};

/** 组织成员 */
export type AdminOrgMember = {
  user_id: string;
  username: string;
  display_name?: string | null;
  email?: string | null;
  /** 平台身份,与组织内角色是两层概念 */
  platform_role: UserRole;
  member_status: "active" | "suspended";
  role_ids: string[];
  roles: AdminOrgRoleBrief[];
  joined_at?: string | null;
};

/** 组织成员列表响应 */
export type AdminOrgMemberListData = {
  org_id: string;
  members: AdminOrgMember[];
};

/** 可加入组织的普通用户候选 */
export type AdminOrgUserCandidate = {
  user_id: string;
  username: string;
  display_name?: string | null;
  email?: string | null;
};

/** 可加入组织的普通用户候选列表 */
export type AdminOrgUserCandidateListData = {
  users: AdminOrgUserCandidate[];
  pagination: PaginationMeta;
};

/** 角色(权限码集合) */
export type AdminRole = {
  role_id: string;
  org_id?: string | null;
  key: string;
  name: string;
  description: string;
  /** 系统内置角色只读 */
  is_system: boolean;
  /** 作用域: platform=平台身份角色(users.role 的可读记录), organization=组织角色/模板 */
  scope: "platform" | "organization";
  permission_codes: string[];
  assignment_count: number;
};

/** 角色列表响应 */
export type AdminRoleListData = {
  roles: AdminRole[];
};

/** 权限码(动作许可,不等于角色) */
export type AdminPermission = {
  code: string;
  resource: string;
  action: string;
  category: string;
  /** 作用面（admin / organization / business / retired），旧响应可缺省 */
  surface?: string;
  name: string;
  description: string;
  is_builtin: boolean;
};

/** 权限码目录响应(按分类分组) */
export type AdminPermissionListData = {
  permissions: AdminPermission[];
  categories: Record<string, AdminPermission[]>;
};

/** 有效访问中的角色项 */
export type AdminEffectiveRole = {
  role_id: string;
  key: string;
  name: string;
  org_id?: string | null;
};

/** 有效权益(与权限分区返回,计划不产出权限) */
export type AdminEffectiveEntitlements = {
  plan_key?: string | null;
  plan_name?: string | null;
  source: "org" | "user" | "default" | "none";
  values: Record<string, unknown>;
  /** 是否豁免套餐约束(超级管理员/平台管理员) */
  exempt?: boolean;
};

/** 有效访问预览(只读,不参与鉴权) */
export type AdminEffectiveAccess = {
  user_id: string;
  username: string;
  platform_role: UserRole;
  org_id?: string | null;
  roles: AdminEffectiveRole[];
  permissions: string[];
  entitlements: AdminEffectiveEntitlements;
};

/** 订阅计划类别 */
export type PlanScope = "personal" | "organization" | "both";

/** 订阅计划(权益包) */
export type AdminPlan = {
  key: string;
  name: string;
  rank: number;
  description: string;
  is_default: boolean;
  is_public: boolean;
  status: string;
  scope?: PlanScope;
  entitlements: Record<string, unknown>;
};

/** 订阅计划列表响应 */
export type AdminPlanListData = {
  plans: AdminPlan[];
};

/** 订阅 */
export type AdminSubscription = {
  subject_type: "user" | "org";
  subject_id: string;
  plan_key: string;
  status: string;
  started_at?: string | null;
  current_period_end?: string | null;
};

/** 取消用户订阅结果 */
export type AdminCancelSubscriptionResult = {
  subject_type: "user" | "org";
  subject_id: string;
  plan_key: string;
  plan_name?: string | null;
  status: string;
  canceled_at?: string | null;
  expired_grants: number;
};

/** 新建组织参数 */
export type CreateOrganizationParams = {
  slug: string;
  name: string;
  description?: string;
  owner_user_id: string;
  plan_key?: string;
};

/** 更新组织参数(部分更新) */
export type UpdateOrganizationParams = {
  slug?: string;
  name?: string;
  description?: string;
  status?: AdminOrganizationStatus;
  owner_user_id?: string;
};

/** 新建角色参数（org_id 为空表示平台级角色） */
export type CreateRoleParams = {
  org_id?: string | null;
  key: string;
  name: string;
  description?: string;
  permission_codes?: string[];
};

/** 更新角色参数(部分更新) */
export type UpdateRoleParams = {
  name?: string;
  description?: string;
  permission_codes?: string[];
};

/** 更新计划参数(部分更新) */
export type UpdatePlanParams = {
  name?: string;
  description?: string;
  rank?: number;
  is_public?: boolean;
  scope?: PlanScope;
  status?: "active" | "disabled";
  entitlements?: Record<string, unknown>;
};

/** 新建计划参数(类别仅 personal/organization；计划标识由后端生成 UUID) */
export type CreatePlanParams = {
  name: string;
  description?: string;
  rank?: number;
  scope: "personal" | "organization";
  is_public?: boolean;
  is_default?: boolean;
  entitlements?: Record<string, unknown>;
};

/** 分配订阅参数 */
export type AssignSubscriptionParams = {
  plan_key: string;
  current_period_end?: string | null;
};

/** 额度授予项（管理端） */
export type CreditGrant = {
  grant_id: string;
  owner_type: string;
  owner_id: string;
  source: string;
  plan_key?: string | null;
  amount: number;
  consumed: number;
  remaining: number;
  status: string;
  period_start?: string | null;
  period_end?: string | null;
};

/** 额度授予列表响应（管理端） */
export type CreditGrantListData = {
  grants: CreditGrant[];
  total_granted: number;
  total_consumed: number;
  total_remaining: number;
};

/** 额度发放/调整结果 */
export type CreditGrantResult = {
  grant_id?: string | null;
  granted?: number;
  adjusted?: number;
  remaining?: number;
  balance_after?: number;
  period_start?: string | null;
  period_end?: string | null;
};

/** 管理员发放额度参数 */
export type GrantCreditsParams = {
  owner_type: "user" | "org";
  owner_id: string;
  amount: number;
  reason?: string;
  plan_key?: string | null;
  period_start?: string | null;
  period_end?: string | null;
  source_ref?: string | null;
};

/** 管理员调整额度参数（正数发放/负数回收） */
export type AdjustCreditsParams = {
  owner_type: "user" | "org";
  owner_id: string;
  amount: number;
  reason?: string;
  source_ref?: string | null;
};

/** 积分定价配置 */
export type CreditPricing = {
  default_token_rate: number;
  model_multipliers: Record<string, number>;
  feature_multipliers: Record<string, number>;
  cached_token_weight: number;
};

/** 用户端额度来源项 */
export type PlanCreditSource = {
  source: "organization" | "personal" | "credits";
  label: string;
  plan_key?: string | null;
  plan_name?: string;
  status: string;
  granted: number;
  consumed: number;
  remaining: number;
  period_start?: string | null;
  period_end?: string | null;
  valid_until?: string | null;
};

/** 用户端套餐积分摘要 */
export type PlanCreditsSummary = {
  sources: PlanCreditSource[];
  total_granted: number;
  total_consumed: number;
  total_remaining: number;
  can_chat: boolean;
  block_reason?: "no_credit" | "exhausted" | null;
  subscription_status?: "active" | "none";
  effective_until?: string | null;
  period_start?: string | null;
  period_end?: string | null;
  /** 是否豁免套餐约束(超级管理员/平台管理员) */
  plan_exempt?: boolean;
};

/** 用户端积分流水项 */
export type CreditLedgerItem = {
  direction: string;
  amount: number;
  reason: string;
  plan_key?: string | null;
  ref_type?: string | null;
  ref_id?: string | null;
  balance_after?: number | null;
  created_at?: string | null;
};

/** 用户端积分流水响应 */
export type CreditLedgerData = {
  items: CreditLedgerItem[];
  total: number;
  page: number;
  page_size: number;
};

/** 用户可升级的公开计划 */
export type UserSubscriptionPlan = {
  key: string;
  name: string;
  description: string;
  rank: number;
  scope: PlanScope;
  entitlements: Record<string, unknown>;
};

/** 用户可升级计划列表响应 */
export type UserSubscriptionPlanListData = {
  plans: UserSubscriptionPlan[];
};

/** 每轮扣费分段明细 */
export type TurnBillingDetail = {
  segment: string;
  owner_type: string;
  owner_id: string;
  grant_id: string;
  plan_key?: string | null;
  token_rate: number;
  tokens: number;
  credits: number;
};

/** 每轮 token 用量明细项 */
export type TurnUsageItem = {
  id: string;
  session_id?: string | null;
  org_id?: string | null;
  model_id?: string | null;
  model_name: string;
  feature: string;
  request_count: number;
  prompt_tokens: number;
  cached_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  billable_tokens: number;
  credit_multiplier: number;
  credits_consumed: number;
  overflow_tokens: number;
  billing_detail: TurnBillingDetail[];
  created_at?: string | null;
};

/** 用户/组织维度 token 用量汇总 */
export type TurnUsageSummary = {
  turn_count: number;
  prompt_tokens: number;
  cached_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  credits_consumed: number;
};

/** 每轮 token 用量响应 */
export type TurnUsageData = {
  items: TurnUsageItem[];
  total: number;
  page: number;
  page_size: number;
  summary: TurnUsageSummary;
};

/** 充值积分结果 */
export type RechargeResult = {
  grant_id: string;
  amount: number;
  balance_after: number;
  remaining: number;
  payment_channel: string;
  status: string;
};

/** 升级套餐结果 */
export type UpgradeResult = {
  plan_key: string;
  plan_name: string;
  scope: string;
  subscription_status: string;
  effective_at: string | null;
  effective_until: string | null;
};

/**
 * 用户会话列表响应(超管用户管理页查看)
 *
 * 会话条目复用Session类型(与用户自身会话列表字段口径一致)。
 */
export type AdminUserSessionsData = {
  user_id: string;
  sessions: Session[];
};

/**
 * 用户资产影响面(删除前预检)
 *
 * 与后端 GET /admin/users/{id}/asset-impact 对齐: 仅统计口径,
 * 不含任何凭证内容与资源详情。
 */
export type AdminAssetImpact = {
  user_id: string;
  bots: {
    total: number;
    private: number;
    team: number;
    public: number;
    acl_shared: number;
  };
  mcp_servers: number;
  a2a_servers: number;
  skills_personal: number;
  inbound_clients: {
    total: number;
    active_last_30d: number;
    last_used_at_max: string | null;
  };
  sessions_last_7d: number;
  /** 删号处置方案(按资产类型, 确认前可见) */
  disposition: AdminAssetDisposition[];
};

/**
 * 删除用户时一类资产的处置方案
 *
 * action:
 * - archive_transfer: 归档并转交超管
 * - disable_transfer: 停用并转交超管
 * - archive: 归档
 * - revoke: 吊销
 */
export type AdminAssetDisposition = {
  asset_type: 'bot' | 'mcp' | 'a2a' | 'skill' | 'inbound';
  label: string;
  total: number;
  action: 'archive_transfer' | 'disable_transfer' | 'archive' | 'revoke';
  action_label: string;
  detail?: string | null;
};

/** 删除用户后的处置结果(与后端返回的计数对齐) */
export type AdminAssetDispositionResult = {
  bots_archived_transferred: number;
  mcp_servers_disabled_transferred: number;
  a2a_servers_disabled_transferred: number;
  skills_archived: number;
  inbound_clients_revoked: number;
};

/** 资产总览-按资产类型汇总 */
export type AdminAssetTypeSummary = {
  bots_total: number;
  bots_private: number;
  bots_team: number;
  bots_public: number;
  mcp_servers: number;
  a2a_servers: number;
  skills_personal: number;
  inbound_clients: number;
  inbound_clients_active_30d: number;
  total: number;
};

/** 资产总览-按属主(用户)聚合的一行 */
export type AdminAssetOwnerItem = {
  user_id: string;
  username: string;
  display_name: string | null;
  role: UserRole;
  is_active: boolean;
  bots_private: number;
  bots_team: number;
  bots_public: number;
  mcp_servers: number;
  a2a_servers: number;
  skills_personal: number;
  inbound_clients: number;
  total: number;
};

/** 资产总览响应(超管) */
export type AdminAssetOverview = {
  summary: AdminAssetTypeSummary;
  items: AdminAssetOwnerItem[];
  pagination: PaginationMeta;
};

/**
 * 删除用户附加确认参数
 *
 * - confirmUserId: 用户存在资产时必须显式回填目标用户ID;
 * - forcePublic: 公开Bot硬阻断的放行位(超管);
 * - revokeInbound: 近30天活跃入站凭证硬阻断的放行位;
 * - archiveAssets: 资源级处置(推荐): Bot归档并转交、自建MCP/A2A停用并转交、
 *   个人技能归档、入站凭证吊销; 开启后不再需要 forcePublic/revokeInbound。
 */
export type DeleteUserOptions = {
  confirmUserId?: string;
  revokeInbound?: boolean;
  forcePublic?: boolean;
  archiveAssets?: boolean;
};

/**
 * 更新用户基本信息参数(支持部分更新,仅传需要修改的字段)
 *
 * username/role/is_active 不在此接口范围:
 * - username 涉及SSO主键不可变更
 * - role/status 已有独立端点
 */
export type UpdateUserProfileParams = {
  display_name?: string | null;
  phone?: string | null;
  email?: string | null;
  avatar?: string | null;
};

/**
 * 管理端用户记忆条目(内容治理,跨用户视角)
 *
 * 与 /api/memories 的属主视角不同: 治理列表含 user_id 与 status,
 * 供管理员巡检不当内容并归档(软删, 用户侧不再注入/检索)。
 */
export type AdminMemoryItem = {
  memory_id: string;
  user_id: string;
  content: string;
  category: "preference" | "fact" | "project";
  /** active=生效 / archived=已归档 */
  status: "active" | "archived";
  /** 来源会话(空=手动添加) */
  source_session_id: string;
  updated_at: string | null;
};

export type AdminMemoryListData = {
  memories: AdminMemoryItem[];
  total: number;
  pagination?: PaginationMeta;
};

/**
 * 管理端个人技能条目(内容治理,跨用户视角)
 *
 * 禁用后用户侧同名指南不再生效(系统技能回退)。
 */
export type AdminPersonalSkillItem = {
  skill_id: string;
  user_id: string;
  name: string;
  description: string;
  /** enabled=生效 / disabled=已禁用 */
  status: "enabled" | "disabled";
  /** 来源会话(空=手动添加) */
  source_session_id: string;
  updated_at: string | null;
};

export type AdminPersonalSkillListData = {
  skills: AdminPersonalSkillItem[];
  total: number;
  pagination?: PaginationMeta;
};

/**
 * 桌面端发布记录(AV轮版本管理, 一次EXE版本发布)
 */
export type AdminDesktopReleaseItem = {
  id: string;
  /** 版本号(x.y.z, 全局唯一) */
  version: string;
  /** 发布说明(升级引导时展示) */
  notes: string;
  /** 安装包OSS直链(浏览器可直达下载) */
  file_url: string;
  /** 原始文件名 */
  filename: string;
  /** 安装包大小(字节) */
  file_size: number;
  /** 发布时间(ISO字符串) */
  created_at: string;
};

export type AdminDesktopReleaseListData = {
  releases: AdminDesktopReleaseItem[];
  total: number;
  pagination?: PaginationMeta;
};

/**
 * 技能使用统计(C4效果回流, 使用次数降序)
 */
export type SkillUsageStatItem = {
  /** 稳定技能ID(统一技能中心口径, 旧统计可能缺失) */
  skill_id?: string;
  skill_name: string;
  uses: number;
  /** 工具调用成功率(0-1) */
  tool_success_rate: number;
  /** 会话成功完成率(0-1, 终局done回填) */
  session_done_rate: number;
};

/**
 * MCP工具信息(name+description,来自tools接口)
 */
export type McpToolInfo = {
  name: string;
  description?: string;
};

/**
 * 管理端MCP服务列表项
 *
 * 鉴权字段不在管理面暴露(B模式标准): 生效策略由分类派生——
 * platform→user_api_key(个人密钥经用户MCP分配接口配置),system→none。
 */
export type AdminMCPServer = {
  server_name: string;
  transport: MCPTransport;
  enabled: boolean;
  description?: string | null;
  url?: string | null;
  /** 管理端仅返回全局配置(用户自建在"服务使用情况"中审计) */
  category: "system" | "platform";
  /** 所有者ID(null=全局配置) */
  owner_user_id?: string | null;
  platform_name?: string | null;
  tools: string[];
  /** 可缓存工具白名单(bare tool name,运行时聚合为 mcp_{server}_{tool}) */
  cacheable_tools: string[];
  /** 幂等去重工具白名单(bare tool name,运行时聚合为 mcp_{server}_{tool}) */
  idempotent_tools: string[];
  /** 单次工具调用超时(秒,null=平台默认) */
  invoke_timeout: number | null;
  /** 单服务并发上限(null=平台默认) */
  max_concurrency: number | null;
  authorized_user_count: number;
};

export type AdminMCPServerListData = {
  mcp_servers: AdminMCPServer[];
  pagination?: PaginationMeta;
};

/**
 * MCP服务健康快照(本副本口径)
 *
 * state为推导状态: circuit_open(熔断) > unreachable(连接不可用) > degraded(最近失败) > ok > unknown
 * 延迟为最近窗口样本(排障看p95/max),calls_total为进程启动以来累计。
 */
export type AdminMCPServerHealthItem = {
  server_name: string;
  state: "ok" | "degraded" | "unreachable" | "circuit_open" | "unknown";
  registered: boolean;
  connection_healthy: boolean | null;
  connection_changed_at: number | null;
  circuit_state: "closed" | "open" | "half_open" | null;
  calls_total: number;
  calls_failed: number;
  success_rate: number | null;
  consecutive_failures: number;
  status_counts: Record<string, number>;
  avg_latency_ms: number | null;
  p95_latency_ms: number | null;
  max_latency_ms: number | null;
  sample_count: number;
  last_ok_at: number | null;
  last_failure_at: number | null;
  last_failure_status: string | null;
  last_failure_message: string | null;
  tool_count: number | null;
  max_concurrency: number | null;
};

export type AdminMCPServerHealthData = {
  servers: AdminMCPServerHealthItem[];
  /** 采集副本标识(hostname:pid) */
  replica: string;
  /** 统计口径: 单副本进程内,跨副本聚合看Prometheus */
  scope: string;
};

/**
 * 管理端A2A服务列表项
 */
export type A2AAuthScheme = "none" | "static_headers" | "bearer_token" | "api_key";

export type AdminA2AServer = {
  id: string;
  base_url: string;
  enabled: boolean;
  /** 管理端仅返回全局配置(用户自建在"服务使用情况"中审计) */
  category: "system" | "platform";
  /** 所有者ID(null=全局配置) */
  owner_user_id?: string | null;
  platform_name?: string | null;
  name?: string | null;
  description?: string | null;
  authorized_user_count: number;
  /** 出站鉴权策略 */
  auth_scheme: A2AAuthScheme;
  /** 凭证是否已配置(后端不回显明文) */
  auth_configured: boolean;
  /** api_key策略的令牌头名 */
  auth_token_header?: string | null;
};

export type AdminA2AServerListData = {
  a2a_servers: AdminA2AServer[];
  pagination?: PaginationMeta;
};

/**
 * 管理端工具包描述符(S3插件化): 包内单个工具条目
 */
export type AdminToolPackTool = {
  /** 工具函数名(LLM调用名) */
  name: string;
  description: string;
  /** 审批分级(read/write/dangerous,审批拦截权威值) */
  effect: "read" | "write" | "dangerous";
};

/**
 * 管理端工具包描述符(S3插件化,注册层元数据)
 */
export type AdminToolPack = {
  name: string;
  display_name: string;
  description: string;
  version: string;
  /** 适用环境(local=用户本机/cloud=云端沙箱/both=跨端) */
  environment: "local" | "cloud" | "both";
  /** 包级效果声明(主等级) */
  declared_effect: "read" | "write" | "dangerous";
  /** 是否按需注入(条件注册,非全量装配) */
  optional: boolean;
  /** 工具清单是否运行时发现(MCP) */
  dynamic_manifest: boolean;
  tools: AdminToolPackTool[];
  /** 效果声明联动警示: 实际分级高于包声明的工具名(声明滞后提示) */
  effect_warnings: string[];
};

export type AdminToolPackListData = {
  packs: AdminToolPack[];
};

/** U7 工具加载状态（只读可观测） */
export type AdminToolLoadingStatus = {
  mode: string;
  requested_groups: string[];
  loaded_packs: Record<string, number>;
  total_tools: number;
  degraded_reason: string | null;
  source: string;
};

/**
 * 用户MCP权限
 */
export type UserMcpPermissions = {
  user_id: string;
  mcp_server_names: string[];
  /** 各服务个人密钥配置状态(true=已配置,不回显明文) */
  api_keys_configured: Record<string, boolean>;
};

/**
 * 用户A2A权限
 */
export type UserA2aPermissions = {
  user_id: string;
  a2a_server_ids: string[];
};

/**
 * 新增MCP服务请求
 *
 * 鉴权字段不暴露(B模式标准): 后端按分类派生(platform→user_api_key,system→none)。
 */
export type CreateMCPServerParams = {
  server_name: string;
  transport?: MCPTransport;
  enabled?: boolean;
  description?: string;
  url?: string;
  headers?: Record<string, unknown>;
  command?: string;
  args?: string[];
  env?: Record<string, unknown>;
  category?: "system" | "platform";
  platform_name?: string;
  /** 可缓存工具白名单(bare tool name) */
  cacheable_tools?: string[];
  /** 幂等去重工具白名单(bare tool name) */
  idempotent_tools?: string[];
  /** 单次工具调用超时(秒,undefined=保持平台默认) */
  invoke_timeout?: number | null;
  /** 单服务并发上限(undefined=保持平台默认) */
  max_concurrency?: number | null;
};

/**
 * 更新MCP服务请求
 */
export type UpdateMCPServerParams = Partial<Omit<CreateMCPServerParams, 'server_name'>>;

/**
 * 新增A2A服务请求
 */
export type CreateA2AServerAdminParams = {
  base_url: string;
  enabled?: boolean;
  category?: "system" | "platform";
  platform_name?: string;
  auth_scheme?: A2AAuthScheme;
  auth_token_header?: string;
  auth_config?: Record<string, unknown>;
};

/**
 * 更新A2A服务请求
 */
export type UpdateA2AServerParams = Partial<CreateA2AServerAdminParams>;

// ==================== 用户自建服务(普通用户自助) ====================

export type UserMCPServer = {
  server_name: string;
  transport: MCPTransport;
  enabled: boolean;
  description?: string | null;
  url?: string | null;
  auth_scheme: "none" | "static_headers";
  /** 凭证是否已配置(后端只回显脱敏值) */
  auth_configured: boolean;
  auth_token_header?: string | null;
  /** 请求头(敏感值已脱敏) */
  headers_masked: Record<string, string>;
  invoke_timeout: number | null;
  max_concurrency: number | null;
};

export type UserMCPServerListData = {
  mcp_servers: UserMCPServer[];
};

export type CreateUserMCPServerParams = {
  server_name: string;
  transport?: MCPTransport;
  enabled?: boolean;
  description?: string;
  url: string;
  auth_scheme?: "none" | "static_headers";
  auth_token_header?: string;
  headers?: Record<string, string>;
  invoke_timeout?: number;
  max_concurrency?: number;
};

export type UpdateUserMCPServerParams = Partial<Omit<CreateUserMCPServerParams, 'server_name'>>;

export type UserA2AServer = {
  id: string;
  base_url: string;
  name: string;
  description?: string | null;
  enabled: boolean;
  auth_scheme: Exclude<A2AAuthScheme, "none">;
  auth_configured: boolean;
  auth_token_header?: string | null;
  auth_config_masked: Record<string, string>;
};

export type UserA2AServerListData = {
  a2a_servers: UserA2AServer[];
};

export type CreateUserA2AServerParams = {
  base_url: string;
  enabled?: boolean;
  auth_scheme: Exclude<A2AAuthScheme, "none">;
  auth_token_header?: string;
  auth_config?: Record<string, unknown>;
};

export type UpdateUserA2AServerParams = Partial<CreateUserA2AServerParams>;

// ==================== 管理端用户服务使用情况 ====================

export type UserServiceUsageItem = {
  kind: "mcp" | "a2a";
  resource_id: string;
  display_name?: string | null;
  base_url?: string | null;
  owner_user_id: string;
  owner_username: string;
  owner_display_name?: string | null;
  enabled: boolean;
  auth_scheme: string;
  auth_configured: boolean;
  invoke_timeout?: number | null;
  max_concurrency?: number | null;
  health_state?: string | null;
  calls_total?: number | null;
  calls_failed?: number | null;
  success_rate?: number | null;
  last_ok_at?: number | null;
  last_failure_at?: number | null;
  last_failure_message?: string | null;
};

export type UserServiceUsageData = {
  kind: "mcp" | "a2a";
  items: UserServiceUsageItem[];
  pagination: PaginationMeta;
};

export type ListUserServiceUsageParams = {
  kind: "mcp" | "a2a";
  page?: number;
  page_size?: number;
  search?: string;
  owner_user_id?: string;
};

// ==================== 管理端资产治理(转移/启停/审核/孤儿) ====================

/** 所有权转移结果(kind=bot/mcp/a2a) */
export type AdminOwnershipTransferResult = {
  kind: string;
  id: string;
  name: string;
  previous_owner_user_id: string | null;
  owner_user_id: string;
};

/** 管理员启停用户自建服务结果(不含任何凭证字段) */
export type AdminUserServiceEnabledResult = {
  id: string;
  name: string | null;
  enabled: boolean;
  owner_user_id: string;
};

/** 公开技能审核队列条目 */
export type AdminSkillReviewItem = {
  skill_id: string;
  name: string;
  description: string;
  owner_user_id: string;
  scope: string;
  status: string;
  review_status: "draft" | "pending" | "approved" | "rejected" | string;
  review_reason: string | null;
  submitted_at: string | null;
  updated_at: string | null;
};

export type AdminSkillReviewListData = {
  skills: AdminSkillReviewItem[];
  total: number;
  page: number;
  page_size: number;
};

export type ListSkillReviewsParams = {
  review_status?: "pending" | "approved" | "rejected";
  page?: number;
  page_size?: number;
};

/** 一类孤儿资产: 总量 + 样例标识 */
export type AdminOrphanAssetGroup = {
  total: number;
  sample: string[];
};

/** 孤儿资产报告(只读) */
export type AdminOrphanAssets = {
  skills: AdminOrphanAssetGroup;
  bots: AdminOrphanAssetGroup;
  mcp_servers: AdminOrphanAssetGroup;
  a2a_servers: AdminOrphanAssetGroup;
  session_bot_bindings: AdminOrphanAssetGroup;
};

/** ThxBro 回复语气档位(设置-个性化) */
export type AssistantTone =
  | "default"
  | "concise"
  | "professional"
  | "warm"
  | "humorous";

/** ThxBro 人设预设(设置-个性化) */
export type AssistantPersonaPreset =
  | "none"
  | "general"
  | "engineer"
  | "teacher"
  | "buddy"
  | "custom";

/** 助理风格与人设设置(后端按用户持久化) */
export type AssistantStyleSettings = {
  tone: AssistantTone;
  persona_preset: AssistantPersonaPreset;
  /** 仅 persona_preset=custom 时生效 */
  persona_text: string;
  updated_at?: string | null;
};

/** 助理风格设置更新入参(缺省字段保持原值) */
export type AssistantStyleUpdateParams = Partial<
  Pick<AssistantStyleSettings, "tone" | "persona_preset" | "persona_text">
>;

/** 资料库-文件库节点类型 */
export type DriveEntryType = "folder" | "file";

/** 资料库-文件库正文类型 */
export type DriveContentKind = "markdown" | "html" | "text" | "binary";

/** 资料库-文件库筛选范围 */
export type DriveEntryFilter = "all" | "favorite" | "shared";

/** 文件库树节点 */
export type DriveEntry = {
  entry_id: string;
  parent_id: string | null;
  entry_type: DriveEntryType;
  name: string;
  extension: string;
  mime_type: string;
  size_bytes: number;
  content_kind: DriveContentKind;
  index_status: string;
  created_at: string;
  updated_at: string;
};

/** 文件库列表 */
export type DriveEntryListData = {
  entries: DriveEntry[];
  total: number;
};

/** 文本正文 */
export type DriveContentData = {
  entry_id: string;
  text_content: string;
  char_count: number;
  updated_at: string;
};

/** 云空间用量 */
export type DriveUsageData = {
  used_bytes: number;
  quota_bytes: number;
  file_count: number;
};

/** 加入对话的文件快照 */
export type DriveAttachmentData = {
  file_id: string;
  filename: string;
  extension: string;
  mime_type: string;
  size: number;
};

/** 站内共享 */
export type DriveShareData = {
  share_id: string;
  entry_id: string;
  grantee_user_id: string;
  permission: "viewer" | "editor";
  created_by: string;
  created_at: string;
};

/** 外链分享 */
export type DriveShareLinkData = {
  link_id: string;
  entry_id: string;
  token: string;
  permission: string;
  expires_at: string | null;
  has_password: boolean;
  revoked_at: string | null;
  created_at: string;
};

/** 管理端用户云空间配额 */
export type AdminDriveUserQuota = {
  user_id: string;
  username: string;
  phone: string;
  email: string;
  used_bytes: number;
  quota_bytes: number;
  file_count: number;
};

/** 管理端用户配额列表响应 */
export type AdminDriveUserQuotaListData = {
  users: AdminDriveUserQuota[];
  pagination?: PaginationMeta;
};
