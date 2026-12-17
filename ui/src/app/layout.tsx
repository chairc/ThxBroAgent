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

import React from 'react'
import type { Metadata, Viewport } from 'next'
import { RootLayoutClient } from './layout-client'
import { APP_NAME } from '@/lib/config/app-config'
import { getServerLocale } from '@/i18n/server'
import { translate } from '@/i18n/translate'
import './globals.css'

/** 公开设置接口中标题/图标/语言所需的最小字段 */
type PublicUiConfig = {
  app_name?: string
  app_logo?: string
  default_locale?: string
  i18n_enabled?: boolean
}

/** 服务端品牌缓存时长(毫秒): 避免每次 SSR 都打后端, 又能较快感知后台改名/换图 */
const BRAND_CACHE_TTL = 10_000
let brandCache: { at: number; value: PublicUiConfig } | null = null

/**
 * 服务端可访问的 API 基础地址
 *
 * 浏览器侧生产环境使用相对路径 /api(经 Nginx 反代), 服务端 fetch 无法使用相对路径,
 * 因此需显式配置容器内网地址(如 http://api:8000/api); 本地开发直接复用绝对地址。
 */
function resolveServerApiBaseUrl(): string | null {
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
async function loadServerUiConfig(): Promise<PublicUiConfig> {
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
    const payload = (await response.json()) as { data?: PublicUiConfig } | null
    const data = payload?.data
    if (!data) {
      brandCache = { at: Date.now(), value: {} }
      return {}
    }
    const value: PublicUiConfig = {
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

export async function generateMetadata(): Promise<Metadata> {
  const config = await loadServerUiConfig()
  const locale = await getServerLocale(config)
  return {
    title: config.app_name || APP_NAME,
    description: translate(locale, 'common.appDescription'),
    icons: {
      icon: config.app_logo || '/icon.png',
    },
  }
}

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  // 移动端软键盘弹出时收缩布局视口(Android Chrome), 避免输入框被键盘遮挡
  interactiveWidget: 'resizes-content',
}

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const config = await loadServerUiConfig()
  const locale = await getServerLocale(config)
  return (
    <html lang={locale} suppressHydrationWarning>
      <body className="overflow-hidden">
        {/* 首屏动效状态: 在 React 挂载前按本机偏好与系统设置写入 data-motion,
            避免用户已关闭动效时仍先播放一次入场动画 */}
        <script
          dangerouslySetInnerHTML={{
            __html:
              "(function(){try{var p=localStorage.getItem('ui-motion-preference')||'system';var r=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;var e=p==='off'?false:p==='on'?true:!r;document.documentElement.setAttribute('data-motion',e?'on':'off')}catch(e){}})()",
          }}
        />
        {/* 首屏主题风格: 在 React 挂载前按本机偏好写入 data-theme,
            避免用户已选新风格时首屏先闪一帧默认风格; 缺失或非法值不写属性(= 现状) */}
        <script
          dangerouslySetInnerHTML={{
            __html:
              "(function(){try{var t=localStorage.getItem('ui-theme-preference');if(t==='azure'||t==='ink'||t==='aurora'){document.documentElement.setAttribute('data-theme',t)}}catch(e){}})()",
          }}
        />
        <RootLayoutClient initialLocale={locale} i18nEnabled={config.i18n_enabled === true}>
          {children}
        </RootLayoutClient>
      </body>
    </html>
  )
}
