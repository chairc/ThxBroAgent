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

'use client'

/**
 * 运行时平台设置 Provider
 *
 * 从后端 /app-config/ui 拉取平台名称/LOGO/侧边栏显隐(免鉴权),
 * 与构建期 NEXT_PUBLIC_APP_NAME 的关系: 构建期值仅作为兜底,
 * 后台数据库配置(DB > config.yaml > 代码默认值)在运行期优先。
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { APP_NAME, APP_NICKNAME } from '@/lib/config/app-config'
import { systemSettingsApi } from '@/lib/api'
import type { AppHeaderMode, LoginBrandLine, NavVisibility, UiSettings } from '@/lib/api'

/** 侧边栏标题样式默认值: 图标 + 平台名称 */
const DEFAULT_HEADER_MODE: AppHeaderMode = 'icon'

/** 登录页标语默认值: 默认留空(未配置时不展示标语行, 避免刷新时闪现默认文案) */
const DEFAULT_LOGIN_BRAND_LINES: LoginBrandLine[] = []

/** 侧边栏显隐默认值: 未配置时全部展示(与改造前行为一致) */
const DEFAULT_NAV: NavVisibility = {
  knowledge: true,
  skills: true,
  plugins: true,
  more: true,
  more_items: {},
}

/** 后端不可用时的兜底设置(构建期品牌名 + 默认导航) */
const FALLBACK: UiSettings = {
  app_name: APP_NAME,
  app_nickname: APP_NICKNAME,
  app_creator: '',
  app_logo: '',
  app_logo_dark: '',
  app_header_mode: DEFAULT_HEADER_MODE,
  app_banner: '',
  app_banner_dark: '',
  login_brand_lines: DEFAULT_LOGIN_BRAND_LINES,
  nav: DEFAULT_NAV,
  default_locale: 'en-US',
  i18n_enabled: false,
}

/** 标语行归一化: 过滤空文案, 非法样式回退常规; 未配置时为空(不展示标语) */
function normalizeBrandLines(lines?: LoginBrandLine[]): LoginBrandLine[] {
  return (lines ?? [])
    .filter((line) => line?.text?.trim())
    .map((line) => ({
      text: line.text.trim(),
      style:
        line.style === 'subtle' || line.style === 'accent'
          ? line.style
          : ('default' as const),
    }))
}

interface AppSettingsContextValue extends UiSettings {
  /** 后台保存后主动刷新(立即反映名称/LOGO/导航变更) */
  refresh: () => Promise<void>
}

const AppSettingsContext = createContext<AppSettingsContextValue>({
  ...FALLBACK,
  refresh: async () => {},
})

/** 合并后端返回值与默认值(兼容后端新增字段/缺省字段) */
function normalize(data?: Partial<UiSettings> | null): UiSettings {
  if (!data) return FALLBACK
  return {
    app_name: data.app_name?.trim() || FALLBACK.app_name,
    app_nickname: data.app_nickname?.trim() || FALLBACK.app_nickname,
    app_creator: data.app_creator ?? '',
    app_logo: data.app_logo ?? '',
    app_logo_dark: data.app_logo_dark ?? '',
    app_header_mode: data.app_header_mode === 'banner' ? 'banner' : DEFAULT_HEADER_MODE,
    app_banner: data.app_banner ?? '',
    app_banner_dark: data.app_banner_dark ?? '',
    login_brand_lines: normalizeBrandLines(data.login_brand_lines),
    nav: {
      ...DEFAULT_NAV,
      ...(data.nav ?? {}),
      more_items: { ...DEFAULT_NAV.more_items, ...(data.nav?.more_items ?? {}) },
    },
    // 语言相关字段: 旧后端缺字段时按「关闭 + 出厂英文」降级
    default_locale: data.default_locale ?? FALLBACK.default_locale,
    i18n_enabled: data.i18n_enabled === true,
  }
}

export function AppSettingsProvider({ children }: { children: React.ReactNode }) {
  const [settings, setSettings] = useState<UiSettings>(FALLBACK)

  const refresh = useCallback(async () => {
    try {
      const data = await systemSettingsApi.getUi()
      setSettings(normalize(data))
    } catch {
      // 公开配置接口不可用时沿用兜底品牌, 不阻断页面渲染
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 挂载时拉取公开设置是合法的一次性同步
    void refresh()
  }, [refresh])

  /**
   * 平台名称 / LOGO 同步浏览器标题与标签页图标
   *
   * Next.js 客户端路由切换(或刷新)时会重新应用静态 metadata(title / icon),
   * 把标题与图标改回构建期默认值。这里监听 <head> 变更, 一旦被改写立即恢复
   * 后台配置, 保证任意页面停留时标题栏都显示平台名称与自定义图标。
   */
  useEffect(() => {
    // 未配置 LOGO 时回退 public/icon.png, 与静态 metadata 保持一致
    const iconHref = settings.app_logo || '/icon.png'

    const applyBrandMeta = () => {
      if (settings.app_name && document.title !== settings.app_name) {
        document.title = settings.app_name
      }

      const links = document.querySelectorAll<HTMLLinkElement>("link[rel~='icon']")
      if (links.length === 0) {
        const link = document.createElement('link')
        link.rel = 'icon'
        link.href = iconHref
        document.head.appendChild(link)
        return
      }
      links.forEach((link) => {
        if (link.getAttribute('href') !== iconHref) {
          link.setAttribute('href', iconHref)
        }
      })
    }

    applyBrandMeta()
    const observer = new MutationObserver(applyBrandMeta)
    observer.observe(document.head, {
      childList: true,
      subtree: true,
      characterData: true,
      attributes: true,
      attributeFilter: ['href', 'rel'],
    })
    return () => observer.disconnect()
  }, [settings.app_name, settings.app_logo])

  const value = useMemo(() => ({ ...settings, refresh }), [settings, refresh])

  return <AppSettingsContext.Provider value={value}>{children}</AppSettingsContext.Provider>
}

/** 读取运行时平台设置 */
export function useAppSettings(): AppSettingsContextValue {
  return useContext(AppSettingsContext)
}

/** 读取浅色 LOGO 地址(未配置时回退内置图标; 深色版本由组件按需用 app_logo_dark 切换) */
export function useAppLogoUrl(): string {
  const { app_logo } = useAppSettings()
  return app_logo || '/icon.png'
}
