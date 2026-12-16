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
 * 国际化运行时 Provider
 *
 * 服务端在根布局注入首屏语言(与 `<html lang>` 同源), 客户端切换语言时写 Cookie、
 * 同步 `<html lang>` 并 `router.refresh()`, 保证刷新后语言保持且无 hydration 差异。
 * 开关关闭时强制 legacy 中文, 与改造前行为一致。
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { useRouter } from 'next/navigation'
import { applyDocumentLocale, writeLocaleCookie } from './client'
import { DEFAULT_LOCALE, LEGACY_LOCALE, type SupportedLocale } from './config'
import { messages as sourceMessages } from './messages/en-US'
import { messages as chineseMessages } from './messages/zh-CN'
import { interpolate } from './translate'
import type { MessageKey, MessageParams } from './types'

export interface I18nContextValue {
  /** 当前界面语言(关闭态固定为 zh-CN) */
  locale: SupportedLocale
  /** 是否开启语言切换(等价 i18n_enabled) */
  enabled: boolean
  /** 翻译函数: `t('nav.newTask')` */
  t: (key: MessageKey, params?: MessageParams) => string
  /** 切换语言(关闭态为 no-op) */
  setLocale: (locale: SupportedLocale) => void
}

/** Provider 外兜底: 与改造前的纯中文界面一致 */
const fallbackContext: I18nContextValue = {
  locale: LEGACY_LOCALE,
  enabled: false,
  t: (key, params) => interpolate(chineseMessages[key] ?? key, params),
  setLocale: () => {},
}

const I18nContext = createContext<I18nContextValue>(fallbackContext)

export function I18nProvider({
  children,
  initialLocale,
  i18nEnabled = false,
}: {
  children: ReactNode
  /** 服务端解析出的首屏语言 */
  initialLocale?: SupportedLocale
  /** 后端是否开启 i18n */
  i18nEnabled?: boolean
}) {
  const router = useRouter()
  const [selected, setSelected] = useState<SupportedLocale>(
    i18nEnabled ? (initialLocale ?? DEFAULT_LOCALE) : LEGACY_LOCALE,
  )

  const locale = i18nEnabled ? selected : LEGACY_LOCALE

  // 语言变化后同步 <html lang>, 让浏览器与辅助技术感知语言
  useEffect(() => {
    applyDocumentLocale(locale)
  }, [locale])

  const setLocale = useCallback(
    (next: SupportedLocale) => {
      if (!i18nEnabled || next === selected) return
      writeLocaleCookie(next)
      applyDocumentLocale(next)
      setSelected(next)
      router.refresh()
    },
    [i18nEnabled, router, selected],
  )

  const value = useMemo<I18nContextValue>(() => {
    const dictionary = locale === DEFAULT_LOCALE ? sourceMessages : chineseMessages
    return {
      locale,
      enabled: i18nEnabled,
      t: (key, params) => interpolate(dictionary[key] ?? sourceMessages[key], params),
      setLocale,
    }
  }, [i18nEnabled, locale, setLocale])

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

/** 读取国际化上下文(Provider 外返回 legacy 中文兜底) */
export function useI18n(): I18nContextValue {
  return useContext(I18nContext)
}
