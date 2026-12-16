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
 * 浏览器侧语言读写
 *
 * 语言偏好以 Cookie 为准(服务端渲染同源读取), 缺失时回退 `<html lang>`
 * (由服务端按同一规则写入), 再回退出厂默认语言。
 */
import {
  DEFAULT_LOCALE,
  LOCALE_COOKIE,
  LOCALE_COOKIE_MAX_AGE,
  normalizeLocale,
  type SupportedLocale,
} from './config'

/**
 * 读取语言偏好 Cookie
 *
 * Returns:
 *   受支持语言; 无 Cookie、非法值或非浏览器环境返回 null
 */
export function readLocaleCookie(): SupportedLocale | null {
  if (typeof document === 'undefined') return null
  for (const part of document.cookie.split(';')) {
    const [name, ...rest] = part.trim().split('=')
    if (name !== LOCALE_COOKIE) continue
    return normalizeLocale(decodeURIComponent(rest.join('=')))
  }
  return null
}

/**
 * 写入语言偏好 Cookie(1 年, Path=/, SameSite=Lax)
 *
 * Args:
 *   locale: 目标语言
 */
export function writeLocaleCookie(locale: SupportedLocale): void {
  if (typeof document === 'undefined') return
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=${LOCALE_COOKIE_MAX_AGE}; samesite=lax`
}

/**
 * 解析当前浏览器应使用的语言
 *
 * Returns:
 *   Cookie → `<html lang>` → 出厂默认语言
 */
export function resolveClientLocale(): SupportedLocale {
  const fromCookie = readLocaleCookie()
  if (fromCookie) return fromCookie
  if (typeof document !== 'undefined') {
    const fromDocument = normalizeLocale(document.documentElement.lang)
    if (fromDocument) return fromDocument
  }
  return DEFAULT_LOCALE
}

/**
 * 同步 `<html lang>` 属性(切换语言后立即生效, 无需等待刷新)
 *
 * Args:
 *   locale: 目标语言
 */
export function applyDocumentLocale(locale: SupportedLocale): void {
  if (typeof document === 'undefined') return
  document.documentElement.lang = locale
}
