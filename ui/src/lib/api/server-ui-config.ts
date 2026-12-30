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
 * 服务端 UI 配置读取（布局/元数据专用，仅可在服务端调用）
 *
 * 浏览器侧生产环境使用相对路径 /api（经 Nginx 反代），服务端 fetch 无法使用相对路径，
 * 因此需显式配置容器内网地址（如 http://api:8000/api）；本地开发直接复用绝对地址。
 * 失败时返回空对象并短时缓存，由静态 metadata 与关闭态兜底。
 */

/** 公开设置接口中标题/图标/语言所需的最小字段 */
export type ServerPublicUiConfig = {
  app_name?: string
  app_logo?: string
  default_locale?: string
  i18n_enabled?: boolean
}

/** 服务端品牌缓存时长(毫秒): 避免每次 SSR 都打后端, 又能较快感知后台改名/换图 */
const BRAND_CACHE_TTL = 10_000
let brandCache: { at: number; value: ServerPublicUiConfig } | null = null

/**
 * 服务端可访问的 API 基础地址
 *
 * Returns:
 *   绝对地址基础 URL；未配置时返回 null
 */
export function resolveServerApiBaseUrl(): string | null {
  const internal = process.env.INTERNAL_API_BASE_URL?.trim()
  if (internal) return internal.replace(/\/$/, '')
  const publicBase = process.env.NEXT_PUBLIC_API_BASE_URL?.trim()
  if (publicBase?.startsWith('http')) return publicBase.replace(/\/$/, '')
  return null
}

/**
 * 读取服务端 UI 配置(失败时返回空对象, 由静态 metadata 与关闭态兜底)
 *
 * 目的: 服务端渲染首屏就把后台配置的平台名称/LOGO 写入 <title> 与 <link rel=icon>,
 * 并把默认语言与 i18n 开关交给根布局, 避免刷新时先闪现构建期默认值。
 */
export async function loadServerUiConfig(): Promise<ServerPublicUiConfig> {
  if (brandCache && Date.now() - brandCache.at < BRAND_CACHE_TTL) return brandCache.value

  const baseUrl = resolveServerApiBaseUrl()
  if (!baseUrl) return {}

  try {
    const response = await fetch(`${baseUrl}/app-config/ui`, {
      cache: 'no-store',
      signal: AbortSignal.timeout(1500),
    })
    if (!response.ok) {
      brandCache = { at: Date.now(), value: {} }
      return {}
    }
    const payload = (await response.json()) as { data?: ServerPublicUiConfig } | null
    const data = payload?.data
    if (!data) {
      brandCache = { at: Date.now(), value: {} }
      return {}
    }
    const value: ServerPublicUiConfig = {
      app_name: typeof data.app_name === 'string' ? data.app_name.trim() : '',
      app_logo: typeof data.app_logo === 'string' ? data.app_logo : '',
      default_locale: typeof data.default_locale === 'string' ? data.default_locale : undefined,
      i18n_enabled: data.i18n_enabled === true,
    }
    brandCache = { at: Date.now(), value }
    return value
  } catch {
    // 缓存失败结果, 避免后端不可用时每个请求都等待超时
    brandCache = { at: Date.now(), value: {} }
    return {}
  }
}
