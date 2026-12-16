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
 * VNC WebSocket URL 构造工具
 *
 * 供内嵌 VNC (embedded-vnc) 和全屏 VNC (vnc-overlay) 共用,
 * 确保两地连接同一后端 WS 端点 /sessions/{sessionId}/vnc。
 */
import { getToken, getApiBaseUrl } from '@/lib/api/fetch'

/**
 * 根据会话 ID 构造 VNC WebSocket 连接 URL
 *
 * 浏览器 WebSocket API 不支持自定义请求头,无法携带 Authorization,
 * 与后端 AuthMiddleware 的回退通道一致: 以 ?token={access_token} 传递认证。
 *
 * apiBase 与 fetch.ts 共用同一解析逻辑: 生产为同源相对路径 /api
 * (内外网域名下均自动适配), 相对路径时按当前窗口协议构造 ws/wss。
 *
 * @param sessionId 会话 ID
 * @returns WebSocket URL (ws:// 或 wss://)
 */
export function buildVNCUrl(sessionId: string): string {
  const apiBase = getApiBaseUrl()

  let host: string
  let pathname: string
  let isHttps: boolean

  try {
    const url = new URL(apiBase)
    host = url.host
    pathname = url.pathname
    isHttps = url.protocol === 'https:'
  } catch {
    host = window.location.host
    pathname = apiBase
    isHttps = window.location.protocol === 'https:'
  }

  const protocol = isHttps ? 'wss:' : 'ws:'
  const token = getToken()
  const authQuery = token ? `?token=${encodeURIComponent(token)}` : ''
  return `${protocol}//${host}${pathname}/sessions/${sessionId}/vnc${authQuery}`
}
