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

import { API_CONFIG, ApiError, get, getApiBaseUrl, getToken, post, put } from "./fetch";
import type {
  AdminDriveUserQuotaListData,
  ApiResponse,
  DriveAttachmentData,
  DriveContentData,
  DriveEntry,
  DriveEntryFilter,
  DriveEntryListData,
  DriveShareData,
  DriveShareLinkData,
  DriveUsageData,
} from "./types";

export type DriveUploadParams = {
  file: File;
  parent_id?: string | null;
};

/** 公开分享外链元信息(令牌即凭证, 仅暴露展示所需字段) */
export type DrivePublicShareMeta = {
  name: string;
  extension: string;
  mime_type: string;
  size_bytes: number;
  updated_at: string;
  has_password: boolean;
};

function publicShareQuery(password?: string): string {
  return password ? `?password=${encodeURIComponent(password)}` : "";
}

/** 资料库-文件库 API */
export const driveApi = {
  listEntries: (params?: {
    parent_id?: string | null;
    filter?: DriveEntryFilter;
  }): Promise<DriveEntryListData> => {
    const query = new URLSearchParams();
    if (params?.parent_id) query.set("parent_id", params.parent_id);
    if (params?.filter) query.set("filter", params.filter);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return get<DriveEntryListData>(`/drive/entries${suffix}`);
  },

  getEntry: (entryId: string): Promise<DriveEntry> =>
    get<DriveEntry>(`/drive/entries/${encodeURIComponent(entryId)}`),

  createFolder: (params: {
    name: string;
    parent_id?: string | null;
  }): Promise<{ entry_id: string }> =>
    post<{ entry_id: string }>("/drive/folders", params),

  createTextFile: (params: {
    name: string;
    format: "markdown" | "html" | "text";
    parent_id?: string | null;
    content?: string;
  }): Promise<DriveEntry> => post<DriveEntry>("/drive/files", params),

  uploadFile: ({ file, parent_id }: DriveUploadParams): Promise<DriveEntry> => {
    const formData = new FormData();
    formData.append("file", file);
    if (parent_id) formData.append("parent_id", parent_id);
    return post<DriveEntry>("/drive/files/upload", formData, {
      timeout: API_CONFIG.uploadTimeout,
    });
  },

  updateEntry: (
    entryId: string,
    params: { name?: string; parent_id?: string | null }
  ): Promise<DriveEntry> =>
    post<DriveEntry>(`/drive/entries/${encodeURIComponent(entryId)}/update`, params),

  deleteEntry: (entryId: string): Promise<null> =>
    post<null>(`/drive/entries/${encodeURIComponent(entryId)}/delete`),

  getContent: (entryId: string): Promise<DriveContentData> =>
    get<DriveContentData>(`/drive/entries/${encodeURIComponent(entryId)}/content`),

  saveContent: (
    entryId: string,
    params: { content: string; base_updated_at: string }
  ): Promise<DriveEntry> =>
    post<DriveEntry>(`/drive/entries/${encodeURIComponent(entryId)}/save`, params),

  createAttachment: (entryId: string): Promise<DriveAttachmentData> =>
    post<DriveAttachmentData>(
      `/drive/entries/${encodeURIComponent(entryId)}/attachment`
    ),

  getDownloadUrl: (entryId: string): Promise<string> =>
    get<{ url: string }>(
      `/drive/entries/${encodeURIComponent(entryId)}/download-url`
    ).then((data) => data.url),

  getProxyDownloadUrl: (entryId: string): string => {
    const token = getToken();
    const url = `${API_CONFIG.baseURL}/drive/entries/${encodeURIComponent(entryId)}/download`;
    return token ? `${url}?token=${encodeURIComponent(token)}` : url;
  },

  search: (query: string, limit = 50): Promise<DriveEntryListData> => {
    const params = new URLSearchParams({ q: query, limit: String(limit) });
    return get<DriveEntryListData>(`/drive/search?${params.toString()}`);
  },

  setFavorite: (entryId: string, favorite: boolean): Promise<null> =>
    post<null>(`/drive/entries/${encodeURIComponent(entryId)}/favorite`, {
      favorite,
    }),

  getUsage: (): Promise<DriveUsageData> => get<DriveUsageData>("/drive/usage"),

  listShares: (entryId: string): Promise<{ shares: DriveShareData[] }> =>
    get<{ shares: DriveShareData[] }>(
      `/drive/entries/${encodeURIComponent(entryId)}/shares`
    ),

  addShare: (
    entryId: string,
    params: { grantee_user_id: string; permission: "viewer" | "editor" }
  ): Promise<DriveShareData> =>
    post<DriveShareData>(
      `/drive/entries/${encodeURIComponent(entryId)}/shares`,
      params
    ),

  removeShare: (entryId: string, granteeUserId: string): Promise<null> =>
    post<null>(
      `/drive/entries/${encodeURIComponent(entryId)}/shares/${encodeURIComponent(granteeUserId)}/delete`
    ),

  listShareLinks: (entryId: string): Promise<{ links: DriveShareLinkData[] }> =>
    get<{ links: DriveShareLinkData[] }>(
      `/drive/entries/${encodeURIComponent(entryId)}/share-links`
    ),

  createShareLink: (
    entryId: string,
    params: { expires_at?: string | null; password?: string }
  ): Promise<DriveShareLinkData> =>
    post<DriveShareLinkData>(
      `/drive/entries/${encodeURIComponent(entryId)}/share-links`,
      params
    ),

  revokeShareLink: (linkId: string): Promise<null> =>
    post<null>(`/drive/share-links/${encodeURIComponent(linkId)}/revoke`),

  grantAgentWrite: (entryId: string, sessionId: string): Promise<null> =>
    post<null>(`/drive/entries/${encodeURIComponent(entryId)}/agent-grant`, {
      session_id: sessionId,
    }),

  /**
   * 读取公开分享外链元信息
   *
   * 公开入口以令牌为凭证, 使用原生 fetch 避免触发登录态刷新/跳转逻辑;
   * 非 200 或缺少数据时抛出 ApiError, 由页面按空 msg 回落本地化提示。
   */
  getPublicShare: async (
    token: string,
    password?: string
  ): Promise<DrivePublicShareMeta> => {
    const response = await fetch(
      `${getApiBaseUrl()}/drive/public/${encodeURIComponent(token)}${publicShareQuery(password)}`
    );
    const payload = (await response.json()) as ApiResponse<DrivePublicShareMeta> | null;
    if (!response.ok || !payload || payload.code !== 200 || !payload.data) {
      throw new ApiError(payload?.code ?? response.status, payload?.msg ?? "");
    }
    return payload.data;
  },

  /** 公开分享外链下载地址(令牌与可选提取码随查询串透传) */
  getPublicShareDownloadUrl: (token: string, password?: string): string =>
    `${getApiBaseUrl()}/drive/public/${encodeURIComponent(token)}/download${publicShareQuery(password)}`,

  listUserQuotas: (
    query = "",
    page = 1,
    pageSize = 20,
  ): Promise<AdminDriveUserQuotaListData> => {
    const params = new URLSearchParams({
      query,
      page: String(page),
      page_size: String(pageSize),
    });
    return get<AdminDriveUserQuotaListData>(
      `/admin/drive/users?${params.toString()}`
    );
  },

  setUserQuota: (
    userId: string,
    quotaBytes: number
  ): Promise<{ user_id: string; quota_bytes: number }> =>
    put<{ user_id: string; quota_bytes: number }>(
      `/admin/drive/users/${encodeURIComponent(userId)}/quota`,
      { quota_bytes: quotaBytes }
    ),

  recomputeUserUsage: (
    userId: string
  ): Promise<{ user_id: string; used_bytes: number }> =>
    post<{ user_id: string; used_bytes: number }>(
      `/admin/drive/users/${encodeURIComponent(userId)}/recompute`
    ),

  getDefaultQuota: (): Promise<{ quota_bytes: number | null }> =>
    get<{ quota_bytes: number | null }>("/admin/drive/default-quota"),

  setDefaultQuota: (
    quotaBytes: number | null
  ): Promise<{ quota_bytes: number | null }> =>
    put<{ quota_bytes: number | null }>("/admin/drive/default-quota", {
      quota_bytes: quotaBytes,
    }),
};
