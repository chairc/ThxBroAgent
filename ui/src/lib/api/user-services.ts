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
  CreateUserA2AServerParams,
  CreateUserMCPServerParams,
  UpdateUserA2AServerParams,
  UpdateUserMCPServerParams,
  UserA2AServer,
  UserA2AServerListData,
  UserMCPServer,
  UserMCPServerListData,
} from "./types";

/**
 * 用户自建 MCP / A2A 服务 API
 *
 * 与 adminApi 的全局配置分离: 仅操作当前登录用户自己的服务,
 * 凭证字段由服务端脱敏后返回,更新时回传脱敏值可保持原凭证。
 */
export const userServiceApi = {
  // ---------- MCP ----------
  listMCPServers: (): Promise<UserMCPServerListData> => {
    return get<UserMCPServerListData>("/user-services/mcp-servers");
  },

  createMCPServer: (params: CreateUserMCPServerParams): Promise<UserMCPServer> => {
    return post<UserMCPServer>("/user-services/mcp-servers", params);
  },

  updateMCPServer: (
    serverName: string,
    params: UpdateUserMCPServerParams
  ): Promise<UserMCPServer> => {
    return put<UserMCPServer>(
      `/user-services/mcp-servers/${encodeURIComponent(serverName)}`,
      params
    );
  },

  setMCPServerEnabled: (serverName: string, enabled: boolean): Promise<UserMCPServer> => {
    return put<UserMCPServer>(
      `/user-services/mcp-servers/${encodeURIComponent(serverName)}/enabled`,
      { enabled }
    );
  },

  deleteMCPServer: (serverName: string): Promise<void> => {
    return del<void>(`/user-services/mcp-servers/${encodeURIComponent(serverName)}`);
  },

  // ---------- A2A ----------
  listA2AServers: (): Promise<UserA2AServerListData> => {
    return get<UserA2AServerListData>("/user-services/a2a-servers");
  },

  createA2AServer: (params: CreateUserA2AServerParams): Promise<UserA2AServer> => {
    return post<UserA2AServer>("/user-services/a2a-servers", params);
  },

  updateA2AServer: (
    serverId: string,
    params: UpdateUserA2AServerParams
  ): Promise<UserA2AServer> => {
    return put<UserA2AServer>(`/user-services/a2a-servers/${serverId}`, params);
  },

  setA2AServerEnabled: (serverId: string, enabled: boolean): Promise<UserA2AServer> => {
    return put<UserA2AServer>(`/user-services/a2a-servers/${serverId}/enabled`, {
      enabled,
    });
  },

  deleteA2AServer: (serverId: string): Promise<void> => {
    return del<void>(`/user-services/a2a-servers/${serverId}`);
  },
};
