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

import type { ApiResponse } from "./types";
import { SSO_CONFIG } from "@/config/app.config";
import { resolveClientLocale } from "@/i18n/client";
import { LEGACY_LOCALE } from "@/i18n/config";
import { translate } from "@/i18n/translate";
import type { MessageKey, MessageParams } from "@/i18n/types";

/**
 * API基础地址解析(内外网双域名自适应)
 *
 * 按环境区分的思路:
 * - NEXT_PUBLIC_API_BASE_URL 显式配置时始终优先(Docker构建注入/本地.env.local)
 * - 生产默认同源相对路径 /api: 请求经 Nginx 反代到后端, 内网/公网域名下
 *   均自动适配, 无 CORS、无硬编码地址
 * - 开发默认直连本机 8000(本地 pnpm dev 场景, 可用 NEXT_PUBLIC_API_BASE_URL 覆盖)
 *
 * 调用时求值(非模块加载时), 便于测试动态切换环境变量。
 */
export function getApiBaseUrl(): string {
  return (
    process.env.NEXT_PUBLIC_API_BASE_URL ||
    (process.env.NODE_ENV === "development"
      ? "http://localhost:8000/api"
      : "/api")
  );
}

export const API_CONFIG = {
  baseURL: getApiBaseUrl(),
  timeout: 30000,
  // 上传专用超时: /api/files后端同步执行OSS上传(含3次退避重试,最坏~35s),
  // 大文件+网关链路耗时更长;沿用默认30s会被AbortController掐断(Network显示canceled)
  uploadTimeout: 300000,
} as const;

const TOKEN_KEY = "auth_token";
const REFRESH_TOKEN_KEY = "auth_refresh_token";

/**
 * 本地错误文案(网络/超时/解析等前端自产文案)
 *
 * 服务端渲染阶段没有 document, 按 legacy 中文输出, 与改动前一致。
 */
function localMessage(key: MessageKey, params?: MessageParams): string {
  const locale = typeof document === "undefined" ? LEGACY_LOCALE : resolveClientLocale();
  return translate(locale, key, params);
}

/**
 * 语言请求头(浏览器侧声明当前语言, SSR 不注入)
 *
 * 后端按 `X-Locale` > `Accept-Language` 解析; 关闭态下后端会忽略该头。
 */
function localeHeaders(): Record<string, string> {
  if (typeof document === "undefined") return {};
  const locale = resolveClientLocale();
  return { "X-Locale": locale, "Accept-Language": locale };
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(TOKEN_KEY, token);
}

export function removeToken(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function setRefreshToken(token: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(REFRESH_TOKEN_KEY, token);
}

// ==================== 认证过期回调 ====================

/** 认证过期时的回调类型 */
type AuthExpiredCallback = () => void;

let _onAuthExpired: AuthExpiredCallback | null = null;

/**
 * 防重入标志: 确保 forceAuthExpired 在一次页面生命周期内只执行一次。
 *
 * 场景: 并发 401(如页面加载时多个 API 同时失败)会各自调用 forceAuthExpired,
 * 导致跳转逻辑被多次触发。跳转前有异步操作(getSSOConfig),在跳转完成前
 * 可能被多次触发,造成竞态。
 *
 * 设置后不重置: 跳转统一为整页导航(window.location.href),页面重载后
 * 标志自然清除,后续 401 可再次触发。
 */
let _authExpiredTriggered = false;

/**
 * 注册认证过期回调（由 AuthProvider 调用）
 * 当 token 刷新失败时触发，用于跳转登录页
 */
export function onAuthExpired(callback: AuthExpiredCallback): void {
  _onAuthExpired = callback;
}

/**
 * 构造当前访问Origin下的SSO回调地址
 *
 * 内外网双域名部署: 内网与公网访问的回调地址不同,后端据此匹配白名单
 * 并选择对应 issuer(公网来源→公网 issuer)。
 */
export function getCurrentCallbackUri(): string {
  return `${window.location.origin}${SSO_CONFIG.callbackPath}`;
}

/**
 * 跳转到SSO授权页(单点登录页面)
 *
 * 直接fetch获取SSO配置(不走request封装,避免401拦截器循环触发),
 * 成功后整页跳转authorize_url: IdP会话有效时自动回调换发新令牌(用户无感知),
 * IdP会话失效时展示IdP登录页。获取配置失败则降级整页跳转应用登录页
 * (登录页会自动发起SSO,形成闭环)。
 *
 * 请求携带callback_uri参数上报当前Origin, 供后端双域名匹配(见getCurrentCallbackUri)。
 *
 * 统一使用window.location.href整页跳转: 页面重载后_authExpiredTriggered
 * 防重入标志自然复位,后续401可再次触发跳转。
 */
export function redirectToSSOLogin(): void {
  if (typeof window === "undefined") return;

  const callbackUri = encodeURIComponent(getCurrentCallbackUri());
  fetch(`${API_CONFIG.baseURL}/auth/sso/config?callback_uri=${callbackUri}`)
    .then((res) => (res.ok ? res.json() : Promise.reject(new Error("SSO config failed"))))
    .then((result) => {
      const authorizeUrl = result?.data?.authorize_url;
      window.location.href = authorizeUrl || "/login";
    })
    .catch(() => {
      window.location.href = "/login";
    });
}

// ==================== Token 自动刷新 ====================

/** 刷新锁：确保并发401只触发一次刷新 */
let _refreshPromise: Promise<boolean> | null = null;

/**
 * 尝试使用 refresh_token 刷新 access_token
 * 并发调用会共享同一个刷新 Promise
 * @returns true=刷新成功, false=刷新失败
 */
async function tryRefreshToken(): Promise<boolean> {
  // 已有刷新在进行中，复用同一个 Promise
  if (_refreshPromise) return _refreshPromise;

  _refreshPromise = (async () => {
    const refreshToken = getRefreshToken();
    if (!refreshToken) return false;

    try {
      const url = `${API_CONFIG.baseURL}/auth/refresh`;
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });

      if (!response.ok) return false;

      const result: ApiResponse<{ access_token: string; refresh_token: string }> = await response.json();
      if (result.code !== 0 && result.code !== 200) return false;
      if (!result.data) return false;

      // 更新本地存储的 token
      setToken(result.data.access_token);
      setRefreshToken(result.data.refresh_token);
      return true;
    } catch {
      return false;
    } finally {
      _refreshPromise = null;
    }
  })();

  return _refreshPromise;
}

/**
 * 处理认证失败：尝试刷新 token，失败则触发过期回调
 * @returns true=刷新成功可重试, false=需跳转登录
 */
async function handleAuthExpired(): Promise<boolean> {
  const refreshed = await tryRefreshToken();
  if (!refreshed) {
    forceAuthExpired();
    return false;
  }
  return true;
}

/**
 * 强制认证过期: 清除令牌并触发过期回调(跳转SSO授权页)
 *
 * 适用场景:
 * - refresh_token 刷新失败
 * - refresh 成功但新 token 仍被拒绝(如用户刚被禁用、token黑名单同步延迟)
 * - 直接 fetch 调用(如文件下载)收到 401
 *
 * 防重入: 并发 401 时仅首次调用触发跳转,后续调用直接返回。
 * 跳转统一为整页导航(window.location.href), 页面重载后标志自然复位。
 *
 * 兜底: 回调未注册时(如AuthProvider尚未挂载)自行跳转SSO授权页,
 * 保证任何时机的401都必然产生跳转,不依赖React挂载时序。
 */
function forceAuthExpired(): void {
  if (_authExpiredTriggered) return;
  _authExpiredTriggered = true;
  removeToken();
  if (_onAuthExpired) {
    _onAuthExpired();
  } else {
    redirectToSSOLogin();
  }
}

/**
 * 触发认证过期(公共API,供非 request 封装的直接 fetch 调用使用)
 *
 * 适用场景:
 * - file.ts downloadFile 等直接 fetch 调用收到 401
 * - 其他绕过 request/createSSEStream 的 HTTP 调用
 *
 * 内部委托给 forceAuthExpired(含防重入保护)。
 */
export function triggerAuthExpired(): void {
  forceAuthExpired();
}

/**
 * 自定义错误类
 */
export class ApiError extends Error {
  constructor(
    public code: number,
    public msg: string,
    public data: unknown = null
  ) {
    super(msg);
    this.name = "ApiError";
  }
}

/**
 * 请求选项
 */
type RequestOptions = RequestInit & {
  timeout?: number;
  skipErrorHandler?: boolean;
};

/**
 * 解析响应
 */
async function parseResponse<T>(response: Response): Promise<ApiResponse<T>> {
  const contentType = response.headers.get("content-type");
  
  if (contentType?.includes("application/json")) {
    return await response.json();
  }
  
  // 处理非 JSON 响应（如文件下载）
  const text = await response.text();
  return {
    code: response.ok ? 0 : response.status,
    msg: response.ok ? "success" : text || response.statusText,
    data: text as unknown as T,
  };
}

/**
 * 处理错误响应
 */
async function handleErrorResponse(response: Response): Promise<never> {
  let errorData: ApiResponse;
  
  try {
    errorData = await parseResponse(response);
  } catch {
    errorData = {
      code: response.status,
      msg: response.statusText || localMessage("errors.requestFailed"),
      data: null,
    };
  }
  
  throw new ApiError(errorData.code, errorData.msg, errorData.data);
}

/**
 * 带超时的 fetch
 */
function fetchWithTimeout(
  url: string,
  options: RequestOptions = {},
  timeout: number = API_CONFIG.timeout
): Promise<Response> {
  return new Promise((resolve, reject) => {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => {
      controller.abort();
      reject(new ApiError(408, localMessage("errors.timeout")));
    }, timeout);

    fetch(url, {
      ...options,
      signal: controller.signal,
    })
      .then((response) => {
        clearTimeout(timeoutId);
        resolve(response);
      })
      .catch((error) => {
        clearTimeout(timeoutId);
        if (error.name === "AbortError") {
          reject(new ApiError(408, localMessage("errors.timeout")));
        } else {
          reject(error);
        }
      });
  });
}

/**
 * 将请求链路异常归一化为 ApiError
 */
function normalizeRequestError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;

  // 处理网络错误
  if (error instanceof TypeError && error.message === "Failed to fetch") {
    return new ApiError(500, localMessage("errors.network"));
  }

  return new ApiError(500, error instanceof Error ? error.message : localMessage("errors.unknown"));
}

/**
 * 构造请求头：默认 JSON 内容类型 + 语言头 + 调用方头 + 认证头
 *
 * FormData 请求体移除 JSON 内容类型，交给浏览器生成 multipart 边界。
 */
function buildRequestHeaders(
  headers: HeadersInit,
  body: BodyInit | null | undefined
): Record<string, string> {
  const mergedHeaders: Record<string, string> = {
    "Content-Type": "application/json",
    ...localeHeaders(),
    ...(headers as Record<string, string>),
  };

  const token = getToken();
  if (token) {
    mergedHeaders["Authorization"] = `Bearer ${token}`;
  }

  if (body instanceof FormData) {
    delete mergedHeaders["Content-Type"];
  }

  return mergedHeaders;
}

/**
 * 复制请求头并按需覆盖 Authorization
 *
 * 无新 token 时保留原有 Authorization 头，与重试前的头语义一致。
 */
function buildRetryHeaders(
  baseHeaders: Record<string, string>,
  token: string | null
): Record<string, string> {
  const retryHeaders = { ...baseHeaders };
  if (token) {
    retryHeaders["Authorization"] = `Bearer ${token}`;
  }
  return retryHeaders;
}

/**
 * 解析响应并处理 HTTP/业务错误
 *
 * 保持既有降级语义：skipErrorHandler 为 true 时 HTTP 错误直接返回原始响应体，
 * 业务错误返回 data；否则分别抛出 ApiError。
 */
async function consumeResponse<T>(
  response: Response,
  skipErrorHandler: boolean
): Promise<T> {
  try {
    // 处理 HTTP 错误状态码
    if (!response.ok) {
      if (skipErrorHandler) {
        return parseResponse<T>(response) as Promise<T>;
      }
      await handleErrorResponse(response);
    }

    const result = await parseResponse<T>(response);

    // 处理业务错误（code 不在成功范围内）
    if (result.code !== 0 && result.code !== 200) {
      if (skipErrorHandler) {
        return result.data as T;
      }
      throw new ApiError(result.code, result.msg, result.data);
    }

    return result.data as T;
  } catch (error) {
    throw normalizeRequestError(error);
  }
}

/**
 * 401 后刷新 token 并重试原请求
 *
 * 刷新失败或重试仍 401 时强制认证过期并抛出会话过期错误；
 * 重试响应交给 consumeResponse 统一解包与降级。
 */
async function retryAfterUnauthorized<T>(
  url: string,
  fetchOptions: Omit<RequestOptions, "timeout" | "skipErrorHandler" | "headers">,
  baseHeaders: Record<string, string>,
  timeout: number,
  skipErrorHandler: boolean
): Promise<T> {
  try {
    const refreshed = await handleAuthExpired();
    if (!refreshed) {
      throw new ApiError(401, localMessage("errors.sessionExpired"));
    }

    // 用新 token 重试原请求
    const retryHeaders = buildRetryHeaders(baseHeaders, getToken());
    const retryResponse = await fetchWithTimeout(
      url,
      { ...fetchOptions, headers: retryHeaders },
      timeout
    );

    // 重试后仍然401: 新token也被拒绝(如用户刚被禁用),强制登出跳转SSO登录页
    if (retryResponse.status === 401) {
      forceAuthExpired();
      throw new ApiError(401, localMessage("errors.sessionExpired"));
    }

    return consumeResponse<T>(retryResponse, skipErrorHandler);
  } catch (error) {
    throw normalizeRequestError(error);
  }
}

/**
 * 核心请求函数（含401自动刷新重试）
 */
export async function request<T = unknown>(
  endpoint: string,
  options: RequestOptions = {}
): Promise<T> {
  const url = endpoint.startsWith("http")
    ? endpoint
    : `${API_CONFIG.baseURL}${endpoint}`;

  const {
    timeout = API_CONFIG.timeout,
    skipErrorHandler = false,
    headers = {},
    ...fetchOptions
  } = options;

  const requestHeaders = buildRequestHeaders(headers, fetchOptions.body);

  try {
    const response = await fetchWithTimeout(
      url,
      {
        ...fetchOptions,
        headers: requestHeaders,
      },
      timeout
    );

    // 401 认证失败：尝试刷新 token 后重试一次
    if (response.status === 401) {
      return retryAfterUnauthorized<T>(
        url,
        fetchOptions,
        requestHeaders,
        timeout,
        skipErrorHandler
      );
    }

    return consumeResponse<T>(response, skipErrorHandler);
  } catch (error) {
    throw normalizeRequestError(error);
  }
}

/**
 * GET 请求
 */
export function get<T = unknown>(
  endpoint: string,
  params?: Record<string, string | number | boolean>,
  options?: RequestOptions
): Promise<T> {
  let url = endpoint;
  
  if (params) {
    const searchParams = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null) {
        searchParams.append(key, String(value));
      }
    });
    const queryString = searchParams.toString();
    if (queryString) {
      url += `?${queryString}`;
    }
  }

  return request<T>(url, {
    ...options,
    method: "GET",
  });
}

/**
 * POST 请求
 */
export function post<T = unknown>(
  endpoint: string,
  data?: unknown,
  options?: RequestOptions
): Promise<T> {
  return request<T>(endpoint, {
    ...options,
    method: "POST",
    body: data instanceof FormData ? data : JSON.stringify(data),
  });
}

/**
 * PUT 请求
 */
export function put<T = unknown>(
  endpoint: string,
  data?: unknown,
  options?: RequestOptions
): Promise<T> {
  return request<T>(endpoint, {
    ...options,
    method: "PUT",
    body: JSON.stringify(data),
  });
}

/**
 * DELETE 请求
 */
export function del<T = unknown>(
  endpoint: string,
  options?: RequestOptions
): Promise<T> {
  return request<T>(endpoint, {
    ...options,
    method: "DELETE",
  });
}

/**
 * 创建流式 SSE 连接（支持 POST 请求，含401自动刷新）
 *
 * 注: 原EventSource版createSSEConnection已移除——EventSource无法携带
 * Authorization头,认证请求必须走本函数(fetch流)以复用401自动刷新链路。
 *
 * @param endpoint  接口路径
 * @param data      请求体
 * @param options   请求选项，可通过 `signal` 传入外部 AbortSignal 以便调用方随时中止连接
 */
export async function createSSEStream(
  endpoint: string,
  data?: unknown,
  options?: RequestOptions
): Promise<ReadableStream<Uint8Array>> {
  const url = endpoint.startsWith("http")
    ? endpoint
    : `${API_CONFIG.baseURL}${endpoint}`;

  const {
    timeout = API_CONFIG.timeout,
    headers = {},
    signal: externalSignal,
    ...fetchOptions
  } = options || {};

  const mergedHeaders: HeadersInit = {
    "Content-Type": "application/json",
    Accept: "text/event-stream",
    ...localeHeaders(),
    ...headers,
  };

  const token = getToken();
  if (token) {
    (mergedHeaders as Record<string, string>)["Authorization"] = `Bearer ${token}`;
  }

  const controller = new AbortController();
  // 只对初始连接设置超时，连接建立后会清除
  const timeoutId = setTimeout(() => {
    controller.abort();
  }, timeout);

  // 将外部 AbortSignal 关联到内部 controller，
  // 这样调用方 abort 时会同时中止底层 fetch 连接
  if (externalSignal) {
    if (externalSignal.aborted) {
      clearTimeout(timeoutId);
      controller.abort();
    } else {
      externalSignal.addEventListener(
        "abort",
        () => {
          clearTimeout(timeoutId);
          controller.abort();
        },
        { once: true },
      );
    }
  }

  const doFetch = async (useToken?: string) => {
    const fetchHeaders: HeadersInit = { ...mergedHeaders };
    if (useToken) {
      (fetchHeaders as Record<string, string>)["Authorization"] = `Bearer ${useToken}`;
    }
    return fetch(url, {
      ...fetchOptions,
      method: "POST",
      headers: fetchHeaders,
      body: JSON.stringify(data),
      signal: controller.signal,
    });
  };

  try {
    let response = await doFetch(token || undefined);

    // 连接已建立，清除初始连接的超时
    clearTimeout(timeoutId);

    // 401 认证失败：尝试刷新 token 后重试一次
    if (response.status === 401) {
      const refreshed = await handleAuthExpired();
      if (!refreshed) {
        throw new ApiError(401, localMessage("errors.sessionExpired"));
      }
      // 用新 token 重试
      const newToken = getToken();
      response = await doFetch(newToken || undefined);
      // 重试后仍401: 新token也被拒绝,强制登出跳转SSO登录页
      if (response.status === 401) {
        forceAuthExpired();
        throw new ApiError(401, localMessage("errors.sessionExpired"));
      }
      if (!response.ok) {
        await handleErrorResponse(response);
      }
    } else if (!response.ok) {
      await handleErrorResponse(response);
    }

    if (!response.body) {
      throw new ApiError(500, localMessage("errors.emptyResponse"));
    }

    return response.body;
  } catch (error) {
    clearTimeout(timeoutId);
    // 忽略 AbortError，这是正常的连接中止
    if (error instanceof Error && error.name === 'AbortError') {
      throw error; // 重新抛出，让调用方处理
    }
    if (error instanceof ApiError) {
      throw error;
    }
    throw new ApiError(500, error instanceof Error ? error.message : localMessage("errors.unknown"));
  }
}

/**
 * 解析 SSE 事件流
 * @param onComment SSE comment帧回调(以:开头的行,如sse_starlette的ping帧)
 *                  用于连接保活指示,不包含事件数据。前端据此重置超时计时器。
 */
export async function parseSSEStream(
  stream: ReadableStream<Uint8Array>,
  onEvent: (event: MessageEvent) => void,
  onError?: (error: Error) => void,
  onComment?: () => void
): Promise<void> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let endedWithCR = false;

  try {
    while (true) {
      const { done, value } = await reader.read();

      if (done) {
        buffer += decoder.decode();
        if (buffer.trim()) {
          processSSEEvent(buffer, onEvent, onError, onComment);
        }
        break;
      }

      let chunk = decoder.decode(value, { stream: true });
      if (!chunk) continue;
      // 上一块末尾的 CR 已作为换行处理，跨块的 LF 不能再开启空行。
      if (endedWithCR && chunk.startsWith("\n")) chunk = chunk.slice(1);
      endedWithCR = chunk.endsWith("\r");
      buffer += chunk.replace(/\r\n?/g, "\n");

      const parts = buffer.split("\n\n");

      // 保留最后一个不完整的事件（可能没有以 \n\n 结尾）
      buffer = parts.pop() || "";

      // 处理完整的事件
      for (const part of parts) {
        if (part.trim()) {
          processSSEEvent(part, onEvent, onError, onComment);
        }
      }
    }
  } catch (error) {
    // 忽略 AbortError，这是正常的连接中止
    if (error instanceof Error && error.name === 'AbortError') {
      return;
    }
    if (onError) {
      onError(error instanceof Error ? error : new Error(localMessage("errors.streamRead")));
    }
  } finally {
    try {
      reader.releaseLock();
    } catch {
      // 忽略 releaseLock 错误，可能已经被释放
    }
  }
}

/**
 * 处理单个 SSE 事件
 */
function processSSEEvent(
  eventText: string,
  onEvent: (event: MessageEvent) => void,
  onError?: (error: Error) => void,
  onComment?: () => void
): void {
  // SSE comment帧(以:开头): 连接保活指示,不包含事件数据
  // sse_starlette的ping帧格式为": ping\n\n",前端据此重置超时计时器
  const trimmed = eventText.trim();
  if (trimmed.startsWith(":")) {
    if (onComment) onComment();
    return;
  }

  let eventType = "message";
  let eventData = "";
  let eventId = "";

  const lines = eventText.split("\n");

  for (const line of lines) {
    if (line.startsWith("event:")) {
      eventType = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      // 支持多行数据
      const dataLine = line.slice(5);
      if (eventData) {
        eventData += "\n" + dataLine;
      } else {
        eventData = dataLine;
      }
    } else if (line.startsWith("id:")) {
      eventId = line.slice(3).trim();
    }
    // 忽略其他行（如 retry:）
  }

  if (eventData) {
    try {
      const data = JSON.parse(eventData.trim());
      onEvent(
        new MessageEvent(eventType, {
          data,
          lastEventId: eventId,
        })
      );
    } catch (error) {
      if (onError) {
        onError(
          error instanceof Error
            ? error
            : new Error(localMessage("errors.sseParse", { detail: eventData }))
        );
      }
    }
  }
}

