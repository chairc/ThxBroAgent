/**
 * 服务端语言解析
 *
 * 与浏览器侧共用同一套优先级: 开关关闭 → legacy 中文; 否则
 * Cookie → `/app-config/ui` 的 `default_locale` → 出厂默认语言。
 */
import { cookies } from 'next/headers'
import {
  DEFAULT_LOCALE,
  LEGACY_LOCALE,
  LOCALE_COOKIE,
  normalizeLocale,
  type SupportedLocale,
} from './config'

/** 服务端可见的 UI 配置片段(来自 GET /app-config/ui) */
export interface ServerLocaleSettings {
  /** 管理端配置的默认语言(缺省 en-US) */
  default_locale?: string
  /** 后端是否开启 i18n(缺省 false) */
  i18n_enabled?: boolean
}

/**
 * 纯函数: 按 Cookie 与 UI 配置解析语言
 *
 * Args:
 *   cookieValue: 语言偏好 Cookie 原值
 *   settings: UI 配置片段(接口不可用时传 null)
 *
 * Returns:
 *   本次渲染使用的语言
 */
export function resolveServerLocale(
  cookieValue: string | null | undefined,
  settings?: ServerLocaleSettings | null,
): SupportedLocale {
  if (settings?.i18n_enabled !== true) return LEGACY_LOCALE
  return (
    normalizeLocale(cookieValue) ??
    normalizeLocale(settings.default_locale) ??
    DEFAULT_LOCALE
  )
}

/**
 * 读取本次请求应使用的语言(服务端组件/布局使用)
 *
 * Args:
 *   settings: UI 配置片段(由调用方拉取, 避免重复请求)
 *
 * Returns:
 *   本次渲染使用的语言
 */
export async function getServerLocale(
  settings?: ServerLocaleSettings | null,
): Promise<SupportedLocale> {
  const store = await cookies()
  return resolveServerLocale(store.get(LOCALE_COOKIE)?.value, settings)
}
