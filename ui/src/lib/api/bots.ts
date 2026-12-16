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

import { get, post, put, del } from "./fetch";

/** Bot 目录项 */
export interface AdminBot {
  id: string;
  slug: string;
  name: string;
  description: string;
  avatar_url: string | null;
  owner_user_id: string | null;
  /** 归属用户名（老响应可能缺失） */
  owner_username?: string | null;
  /** 归属用户显示名（老响应可能缺失） */
  owner_display_name?: string | null;
  transport: string;
  a2a_server_id: string | null;
  visibility: "private" | "team" | "public";
  status: "draft" | "active" | "disabled" | "archived";
  active_version_id: string | null;
  capabilities: Record<string, unknown>;
  metadata: Record<string, unknown>;
  version_no: number | null;
  version_status: string | null;
  created_at: string | null;
  updated_at: string | null;
  can_manage: boolean;
  /** 管理员治理能力：仅停用/归档，不含修改他人配置 */
  can_admin_operate: boolean;
}

export interface AdminBotListData {
  bots: AdminBot[];
  total: number;
}

/** 版本运行配置（后端 extra=forbid；UI 编辑 model/system_prompt/budget/approval） */
export interface BotVersionConfig {
  model?: {
    name?: string;
    temperature?: number | null;
    max_output_tokens?: number | null;
  };
  system_prompt?: string;
  budget?: Record<string, unknown>;
  approval?: Record<string, unknown>;
  [key: string]: unknown;
}

/** U8：Bot 版本配置的全局默认值（继承回显数据源） */
export interface BotRuntimeDefaults {
  budget: {
    enabled: boolean;
    mode: string;
    canary_percent: number;
    soft_ratio: number;
    per_turn: { tokens: number; cost: number };
    session: { tokens: number; cost: number };
    input_price_per_1k: number;
    output_price_per_1k: number;
  };
  approval: {
    mode: string;
    canary_percent: number;
    enforce_tools: string[];
  };
}

export interface AdminBotVersion {
  id: string;
  bot_id: string;
  version_no: number;
  status: "draft" | "published";
  config: BotVersionConfig;
  card_json: Record<string, unknown>;
  rollout_percent: number;
  created_by: string;
  published_by: string | null;
  published_at: string | null;
  created_at: string | null;
}

export interface AdminBotVersionListData {
  versions: AdminBotVersion[];
  total: number;
}

export interface AdminBotAclGrant {
  subject_type: "user" | "role";
  subject_id: string;
  permission: "view" | "use" | "manage";
}

export interface AdminBotAclListData {
  grants: AdminBotAclGrant[];
  total: number;
}

/** U4 群成员（不含运行配置） */
export interface BotGroupMember {
  bot_id: string;
  slug: string;
  name: string;
  avatar_url: string | null;
  bot_version_id: string | null;
  role: "coordinator" | "member" | string;
  member_status: string;
  /** missing 表示 Bot 已被删除（成员列表仍保留并显式标注） */
  bot_status: string;
}

export interface BotGroupSession {
  session_id: string;
  title: string;
  bot_mode: string;
  coordinator_bot_id: string;
  members: BotGroupMember[];
}

export interface CreateBotGroupParams {
  member_bot_ids: string[];
  coordinator_bot_id?: string;
  title?: string;
}

export interface CreateBotParams {
  slug: string;
  name: string;
  description?: string;
  visibility?: string;
  config?: BotVersionConfig;
}

/** 入站凭证（U6：Bot 对外地址 / 凭证状态） */
export interface BotInboundClient {
  id: string
  bot_id: string
  name: string
  scheme: 'bearer' | 'api_key' | 'hmac' | string
  key_id: string
  status: string
  created_by: string
  created_at: string | null
  revoked_at: string | null
  last_used_at: string | null
}

export interface BotInboundClientListData {
  clients: BotInboundClient[]
  total: number
}

/** 下发结果：secret 只在本次响应出现一次，关闭后不可再取回 */
export interface BotInboundClientIssued extends BotInboundClient {
  secret: string
}

export interface UpdateBotParams {
  name?: string;
  description?: string;
  visibility?: string;
  capabilities?: Record<string, unknown>;
  metadata?: Record<string, unknown>;
}

/**
 * Bot 管理面 API（U3）
 *
 * 对应后端 /bots；写接口要求 BOT_REGISTRY_MODE=on。
 * 权限由后端判定：配置修改限 owner / ACL manage；
 * 管理员仅可对他人 Bot 执行停用/归档（can_admin_operate）。
 */
export const botApi = {
  listBots: (params?: { scope?: string; include_archived?: boolean }): Promise<AdminBotListData> => {
    const query = new URLSearchParams();
    if (params?.scope) query.set("scope", params.scope);
    if (params?.include_archived) query.set("include_archived", "true");
    const qs = query.toString();
    return get<AdminBotListData>(qs ? `/bots?${qs}` : "/bots");
  },

  getBot: (botId: string): Promise<AdminBot> => get<AdminBot>(`/bots/${botId}`),

  /** 版本编辑页继承回显：部署级 budget/approval 默认值 */
  getRuntimeDefaults: (): Promise<BotRuntimeDefaults> =>
    get<BotRuntimeDefaults>("/bots/config/runtime-defaults"),

  createBot: (params: CreateBotParams): Promise<AdminBot> =>
    post<AdminBot>("/bots", params),

  updateBot: (botId: string, params: UpdateBotParams): Promise<AdminBot> =>
    put<AdminBot>(`/bots/${botId}`, params),

  setStatus: (botId: string, status: string): Promise<AdminBot> =>
    put<AdminBot>(`/bots/${botId}/status`, { status }),

  listVersions: (botId: string): Promise<AdminBotVersionListData> =>
    get<AdminBotVersionListData>(`/bots/${botId}/versions`),

  createVersion: (
    botId: string,
    config: BotVersionConfig,
  ): Promise<AdminBotVersion> =>
    post<AdminBotVersion>(`/bots/${botId}/versions`, { config }),

  updateVersion: (
    botId: string,
    versionId: string,
    config: BotVersionConfig,
  ): Promise<AdminBotVersion> =>
    put<AdminBotVersion>(`/bots/${botId}/versions/${versionId}`, { config }),

  publishVersion: (botId: string, versionId: string): Promise<AdminBotVersion> =>
    post<AdminBotVersion>(`/bots/${botId}/versions/${versionId}/publish`),

  switchActiveVersion: (botId: string, versionId: string): Promise<AdminBot> =>
    post<AdminBot>(`/bots/${botId}/active-version`, { version_id: versionId }),

  listAcl: (botId: string): Promise<AdminBotAclListData> =>
    get<AdminBotAclListData>(`/bots/${botId}/acl`),

  grantAcl: (
    botId: string,
    grant: AdminBotAclGrant,
  ): Promise<AdminBotAclListData> =>
    post<AdminBotAclListData>(`/bots/${botId}/acl`, grant),

  revokeAcl: (
    botId: string,
    grant: AdminBotAclGrant,
  ): Promise<AdminBotAclListData> => {
    const query = new URLSearchParams({
      subject_type: grant.subject_type,
      subject_id: grant.subject_id,
      permission: grant.permission,
    });
    return del<AdminBotAclListData>(`/bots/${botId}/acl?${query.toString()}`);
  },

  /** U6 入站凭证列表（只返回 key_id，不返回明文） */
  listInboundClients: (botId: string): Promise<BotInboundClientListData> =>
    get<BotInboundClientListData>(`/bots/${botId}/inbound-clients`),

  /** U6 下发入站凭证：secret 仅在本次响应出现一次 */
  issueInboundClient: (
    botId: string,
    params: { name?: string; scheme?: 'bearer' | 'api_key' | 'hmac' },
  ): Promise<BotInboundClientIssued> =>
    post<BotInboundClientIssued>(`/bots/${botId}/inbound-clients`, params),

  /** U6 吊销入站凭证 */
  revokeInboundClient: (
    botId: string,
    clientId: string,
  ): Promise<BotInboundClientListData> =>
    del<BotInboundClientListData>(`/bots/${botId}/inbound-clients/${clientId}`),
};

/**
 * 群聊 API（U4）
 *
 * 受后端 BOT_RUNTIME_MODE 控制：关闭时接口按不存在返回 404。
 */export const botGroupApi = {
  createGroup: (params: CreateBotGroupParams): Promise<BotGroupSession> =>
    post<BotGroupSession>("/bots/groups", params),

  getGroup: (sessionId: string): Promise<BotGroupSession> =>
    get<BotGroupSession>(`/bots/groups/${sessionId}`),

  addMember: (sessionId: string, botId: string): Promise<BotGroupSession> =>
    post<BotGroupSession>(`/bots/groups/${sessionId}/members`, { bot_id: botId }),

  removeMember: (sessionId: string, botId: string): Promise<BotGroupSession> =>
    del<BotGroupSession>(`/bots/groups/${sessionId}/members/${botId}`),
};

/**
 * 构造 Bot 入站（A2A）服务基地址
 *
 * Args:
 *   origin: 站点源，如 window.location.origin
 *   slug: Bot 的唯一标识
 *
 * Returns:
 *   入站服务基地址；origin 为空（SSR 首帧）时返回空串
 */
export function buildBotInboundBaseUrl(origin: string, slug: string): string {
  return origin ? `${origin}/api/a2a/bots/${slug}` : "";
}
