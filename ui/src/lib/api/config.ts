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

import { get, post, put } from "./fetch";
import type { AgentConfig, AuthConfig, EmailConfig } from "./types";

/**
 * 配置模块 API
 *
 * 注: MCP/A2A 服务管理相关接口已迁移至 adminApi(管理后台模块),
 * 模型配置走 modelApi(模型目录), 本模块只保留 Agent/登录方式等基础配置接口。
 */
export const configApi = {
  /**
   * 获取 Agent 通用配置
   */
  getAgentConfig: (): Promise<AgentConfig> => {
    return get<AgentConfig>("/app-config/agent");
  },

  /**
   * 更新 Agent 通用配置
   */
  updateAgentConfig: (config: AgentConfig): Promise<AgentConfig> => {
    return post<AgentConfig>("/app-config/agent", config);
  },

  /**
   * 获取登录方式配置(管理员可查看)
   */
  getAuthConfig: (): Promise<AuthConfig> => {
    return get<AuthConfig>("/app-config/auth");
  },

  /**
   * 更新登录方式配置(仅超级管理员,至少需保留一种登录方式)
   */
  updateAuthConfig: (config: AuthConfig): Promise<AuthConfig> => {
    return post<AuthConfig>("/app-config/auth", config);
  },

  getEmailConfig: (): Promise<EmailConfig> => get<EmailConfig>("/admin/email-config"),

  updateEmailConfig: (config: {
    host: string; port: number; username: string; password: string; sender: string;
    use_ssl: boolean; use_starttls: boolean;
  }): Promise<EmailConfig> => put<EmailConfig>("/admin/email-config", config),

  sendTestEmail: (): Promise<{ sent: boolean }> => post<{ sent: boolean }>("/admin/email-config/test", {}),
};
