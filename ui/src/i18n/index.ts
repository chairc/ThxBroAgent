/**
 * 国际化统一出口
 *
 * 业务代码只从这里引入: 组件用 `useI18n()`, 非组件代码用 `translate()` + `resolveClientLocale()`。
 */
export {
  DEFAULT_LOCALE,
  LEGACY_LOCALE,
  LOCALE_COOKIE,
  LOCALE_COOKIE_MAX_AGE,
  LOCALE_LABELS,
  SOURCE_LOCALE,
  SUPPORTED_LOCALES,
  normalizeLocale,
} from './config'
export type { SupportedLocale } from './config'
export type { MessageKey, MessageParams } from './types'
export { applyDocumentLocale, readLocaleCookie, resolveClientLocale, writeLocaleCookie } from './client'
export { interpolate, translate } from './translate'
export { formatNumber } from './format'
export { I18nProvider, useI18n } from './provider'
export type { I18nContextValue } from './provider'
