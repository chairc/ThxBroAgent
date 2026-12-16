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
 * 国际化常量与语言归一化
 *
 * 纪律: 源语言固定为 en-US(所有字典模板的基准), 默认语言 en-US 且可由管理端修改,
 * 关闭态(i18n_enabled=false)强制使用 legacy 中文, 保证与改造前逐字节一致。
 */
export const SUPPORTED_LOCALES = ['en-US', 'zh-CN'] as const

export type SupportedLocale = (typeof SUPPORTED_LOCALES)[number]

/** 源语言: 所有字典模板的基准 */
export const SOURCE_LOCALE: SupportedLocale = 'en-US'
/** 默认语言: 管理端可改(出厂 en-US) */
export const DEFAULT_LOCALE: SupportedLocale = 'en-US'
/** 关闭态强制语言: 保持与改动前一致 */
export const LEGACY_LOCALE: SupportedLocale = 'zh-CN'

/** 语言偏好 Cookie 名(服务端与浏览器同源读取) */
export const LOCALE_COOKIE = 'NEXT_LOCALE'
/** 语言偏好 Cookie 有效期(秒, 1 年) */
export const LOCALE_COOKIE_MAX_AGE = 60 * 60 * 24 * 365

/** 语言切换菜单展示名(使用各语言的自称, 不翻译) */
export const LOCALE_LABELS: Record<SupportedLocale, string> = {
  'en-US': 'English',
  'zh-CN': '简体中文',
}

/** Accept-Language 主语言前缀到受支持语言的映射(缺少区域码时按主语言归属) */
const LANGUAGE_PREFIX_MAP: Record<string, SupportedLocale> = {
  en: 'en-US',
  zh: 'zh-CN',
}

/**
 * 把任意语言标记归一化为受支持语言
 *
 * Args:
 *   value: 语言标记, 如 `zh-CN`、`zh_CN`、`en`
 *
 * Returns:
 *   受支持语言; 无法识别时返回 null
 */
export function normalizeLocale(value?: string | null): SupportedLocale | null {
  if (!value) return null
  const tag = value.trim().replace(/_/g, '-')
  if (!tag) return null
  const lowered = tag.toLowerCase()
  const exact = SUPPORTED_LOCALES.find((candidate) => candidate.toLowerCase() === lowered)
  if (exact) return exact
  return LANGUAGE_PREFIX_MAP[lowered.split('-', 1)[0]] ?? null
}
