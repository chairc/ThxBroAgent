import React from 'react'
import type { Metadata, Viewport } from 'next'
import { RootLayoutClient } from './layout-client'
import { APP_NAME } from '@/lib/app-config'
import './globals.css'

/** 公开设置接口中标题/图标所需的最小字段 */
type PublicBrand = { app_name?: string; app_logo?: string }

/** 服务端品牌缓存时长(毫秒): 避免每次 SSR 都打后端, 又能较快感知后台改名/换图 */
const BRAND_CACHE_TTL = 10_000
let brandCache: { at: number; value: PublicBrand } | null = null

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
 * 读取服务端品牌配置(失败时返回空对象, 由静态 metadata 兜底)
 *
 * 目的: 服务端渲染首屏就把后台配置的平台名称/LOGO 写入 <title> 与 <link rel=icon>,
 * 避免刷新时先闪现构建期默认的标题与默认图标。
 */
async function loadServerBrand(): Promise<PublicBrand> {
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
    const payload = (await response.json()) as { data?: PublicBrand } | null
    const data = payload?.data
    if (!data) {
      brandCache = { at: Date.now(), value: {} }
      return {}
    }
    const value: PublicBrand = {
      app_name: typeof data.app_name === 'string' ? data.app_name.trim() : '',
      app_logo: typeof data.app_logo === 'string' ? data.app_logo : '',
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
  const brand = await loadServerBrand()
  return {
    title: brand.app_name || APP_NAME,
    description: '这是一个行动引擎，它超越了答案的范畴，可以执行任务、自动化工作流程，并扩展您的能力。',
    icons: {
      icon: brand.app_logo || '/icon.png',
    },
  }
}

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  // 移动端软键盘弹出时收缩布局视口(Android Chrome), 避免输入框被键盘遮挡
  interactiveWidget: 'resizes-content',
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN" suppressHydrationWarning>
      <body className="overflow-hidden">
        {/* 首屏动效状态: 在 React 挂载前按本机偏好与系统设置写入 data-motion,
            避免用户已关闭动效时仍先播放一次入场动画 */}
        <script
          dangerouslySetInnerHTML={{
            __html:
              "(function(){try{var p=localStorage.getItem('ui-motion-preference')||'system';var r=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;var e=p==='off'?false:p==='on'?true:!r;document.documentElement.setAttribute('data-motion',e?'on':'off')}catch(e){}})()",
          }}
        />
        <RootLayoutClient>{children}</RootLayoutClient>
      </body>
    </html>
  )
}
