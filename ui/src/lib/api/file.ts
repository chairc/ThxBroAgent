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

import { get, post, getToken, API_CONFIG, triggerAuthExpired } from "./fetch";
import type { FileInfo, FileUploadParams } from "./types";
import { resolveClientLocale } from "@/i18n/client";
import { translate } from "@/i18n/translate";

/**
 * 文件模块 API
 */
export const fileApi = {
  /**
   * 上传文件
   * @param params 上传参数，包含文件和可选的会话 ID
   * @returns 文件信息
   */
  uploadFile: async (params: FileUploadParams): Promise<FileInfo> => {
    const formData = new FormData();
    formData.append("file", params.file);

    if (params.session_id) {
      formData.append("session_id", params.session_id);
    }

    return post<FileInfo>("/files", formData, { timeout: API_CONFIG.uploadTimeout });
  },

  /**
   * 获取文件信息
   * @param fileId 文件 ID
   * @returns 文件信息
   */
  getFileInfo: (fileId: string): Promise<FileInfo> => {
    return get<FileInfo>(`/files/${fileId}`);
  },

  /**
   * 下载文件(携带JWT认证令牌)
   * @param fileId 文件 ID
   * @returns Blob 对象
   *
   * 直接使用 fetch(不走 request 封装)因为返回的是二进制 Blob 非 JSON,
   * 需手动处理 401: 触发 triggerAuthExpired 跳转 SSO 登录页。
   */
  downloadFile: async (fileId: string): Promise<Blob> => {
    const token = getToken();
    const response = await fetch(
      `${API_CONFIG.baseURL}/files/${fileId}/download`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }
    );

    // 401 认证失败: 触发登出跳转SSO登录页(与 request 封装行为一致)
    if (response.status === 401) {
      triggerAuthExpired();
      throw new Error(translate(resolveClientLocale(), "errors.sessionExpired"));
    }

    if (!response.ok) {
      throw new Error(
        translate(resolveClientLocale(), "errors.downloadFailed", { detail: response.statusText }),
      );
    }

    return response.blob();
  },

  /**
   * 获取文件OSS直链(浏览器直接访问,绕开API代理下载)
   * @param fileId 文件 ID
   * @returns OSS直链URL(已附加友好文件名响应头参数)
   * @throws 直链不可用(未同步/URL乱码)时抛错,调用方应回退 downloadFile 代理下载
   */
  getDirectDownloadUrl: async (fileId: string): Promise<string> => {
    const data = await get<{ url: string }>(`/files/${fileId}/download-url`);
    return data.url;
  },

  /**
   * 获取文件下载URL(含token查询参数,用于浏览器直接访问)
   * @param fileId 文件 ID
   * @returns 带认证令牌的文件下载 URL
   */
  getFileDownloadUrl: (fileId: string): string => {
    const token = getToken();
    const url = `${API_CONFIG.baseURL}/files/${fileId}/download`;
    return token ? `${url}?token=${encodeURIComponent(token)}` : url;
  },
};

