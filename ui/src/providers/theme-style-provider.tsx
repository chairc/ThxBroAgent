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

import { createContext, useCallback, useContext, useEffect, useMemo, useSyncExternalStore } from 'react'
import {
  DEFAULT_THEME_ID,
  THEME_STORAGE_KEY,
  applyThemeAttribute,
  normalizeThemeId,
  type ThemeId,
} from '@/lib/ui/theme-registry'

/** 主题风格上下文值：当前风格与更新方法 */
type ThemeStyleContextValue = {
  /** 当前主题风格 */
  themeId: ThemeId
  /** 更新风格并持久化到本机 */
  setThemeId: (next: ThemeId) => void
}

/** Provider 外渲染时的兜底：默认风格、不抛错，保持既有行为 */
const FALLBACK: ThemeStyleContextValue = {
  themeId: DEFAULT_THEME_ID,
  setThemeId: () => {},
}

const ThemeStyleContext = createContext<ThemeStyleContextValue>(FALLBACK)

/** 存储不可用（隐私模式等）时的会话内兜底值 */
let sessionFallback: ThemeId | null = null

/** 本标签页内的订阅者：storage 事件不跨当前标签页触发，需要手动广播 */
const listeners = new Set<() => void>()

/**
 * 读取本机保存的主题风格
 *
 * Returns:
 *   合法风格 id；缺失或非法值回落默认风格
 */
function readStoredThemeId(): ThemeId {
  try {
    return normalizeThemeId(window.localStorage.getItem(THEME_STORAGE_KEY))
  } catch {
    return sessionFallback ?? DEFAULT_THEME_ID
  }
}

/**
 * 写入本机主题风格
 *
 * Args:
 *   next: 目标主题风格
 */
function writeStoredThemeId(next: ThemeId): void {
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, next)
    sessionFallback = null
  } catch {
    sessionFallback = next
  }
}

/**
 * 订阅主题风格变化
 *
 * Args:
 *   onStoreChange: 存储变化时的回调
 *
 * Returns:
 *   取消订阅函数
 */
function subscribeThemeStyle(onStoreChange: () => void): () => void {
  listeners.add(onStoreChange)
  const handleStorage = (event: StorageEvent) => {
    if (event.key === THEME_STORAGE_KEY) onStoreChange()
  }
  window.addEventListener('storage', handleStorage)

  return () => {
    listeners.delete(onStoreChange)
    window.removeEventListener('storage', handleStorage)
  }
}

/**
 * 服务端快照：固定默认风格，保证水合一致
 *
 * Returns:
 *   默认主题风格
 */
function getServerThemeId(): ThemeId {
  return DEFAULT_THEME_ID
}

/**
 * 主题风格 Provider
 *
 * 职责：
 * - 以本机存储为外部数据源读取当前风格（`useSyncExternalStore`），跨标签页与本标签页同步；
 * - 把当前风格写入 `<html data-theme>`，供 globals.css 主题变量块生效；
 * - 暴露 `useThemeStyle()` 给切换 UI 渲染选中态。
 *
 * 与 next-themes 完全解耦：只读写 data-theme 与本机存储，不触碰 `.dark`。
 * 首屏防闪由根布局中的内联脚本完成（在 Provider 挂载前写入属性）。
 */
export function ThemeStyleProvider({ children }: { children: React.ReactNode }) {
  const themeId = useSyncExternalStore(subscribeThemeStyle, readStoredThemeId, getServerThemeId)

  useEffect(() => {
    applyThemeAttribute(themeId)
  }, [themeId])

  const setThemeId = useCallback((next: ThemeId) => {
    writeStoredThemeId(next)
    for (const listener of listeners) listener()
  }, [])

  const value = useMemo<ThemeStyleContextValue>(
    () => ({ themeId, setThemeId }),
    [themeId, setThemeId],
  )

  return <ThemeStyleContext.Provider value={value}>{children}</ThemeStyleContext.Provider>
}

/** 读取当前主题风格与更新方法 */
export function useThemeStyle(): ThemeStyleContextValue {
  return useContext(ThemeStyleContext)
}
