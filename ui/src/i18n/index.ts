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
