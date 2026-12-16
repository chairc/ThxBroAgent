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

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import {
  DEFAULT_MOTION_PREFERENCE,
  MOTION_STORAGE_KEY,
  REDUCED_MOTION_QUERY,
  applyMotionAttribute,
  normalizeMotionPreference,
  resolveMotionEnabled,
  type MotionPreference,
} from '@/lib/ui/motion'

/** 动效上下文值：偏好、生效状态与系统设置 */
type MotionContextValue = {
  /** 用户偏好（system / on / off） */
  preference: MotionPreference
  /** 更新偏好并持久化到本机 */
  setPreference: (next: MotionPreference) => void
  /** 当前是否应播放动效 */
  enabled: boolean
  /** 系统是否开启「减少动态效果」 */
  systemReducedMotion: boolean
}

/** Provider 外渲染时的兜底：不播放动效、不抛错，保持既有行为 */
const FALLBACK: MotionContextValue = {
  preference: DEFAULT_MOTION_PREFERENCE,
  setPreference: () => {},
  enabled: false,
  systemReducedMotion: false,
}

const MotionContext = createContext<MotionContextValue>(FALLBACK)

/**
 * 动效 Provider
 *
 * 职责：
 * - 挂载时读取本机偏好与系统「减少动态效果」设置；
 * - 监听系统设置变化与跨标签页的 storage 事件；
 * - 计算最终生效值并写入 `<html data-motion>`，供 CSS 统一门控；
 * - 暴露 `useMotion()` 给组件做「关闭态不渲染动效类名」的判断。
 *
 * 首屏防闪由根布局中的内联脚本完成（在 Provider 挂载前写入属性）。
 */
export function MotionProvider({ children }: { children: React.ReactNode }) {
  const [preference, setPreferenceState] = useState<MotionPreference>(DEFAULT_MOTION_PREFERENCE)
  const [systemReducedMotion, setSystemReducedMotion] = useState(false)

  useEffect(() => {
    let stored: string | null = null
    try {
      stored = window.localStorage.getItem(MOTION_STORAGE_KEY)
    } catch {
      // 隐私模式等场景读写抛错：沿用默认偏好
    }
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 挂载时同步本机偏好与系统设置是一次性初始化
    setPreferenceState(normalizeMotionPreference(stored))

    const mediaQuery = window.matchMedia?.(REDUCED_MOTION_QUERY)
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 挂载时同步系统设置是一次性初始化
    setSystemReducedMotion(Boolean(mediaQuery?.matches))

    const handleSystemChange = (event: MediaQueryListEvent) => setSystemReducedMotion(event.matches)
    mediaQuery?.addEventListener?.('change', handleSystemChange)

    const handleStorage = (event: StorageEvent) => {
      if (event.key === MOTION_STORAGE_KEY) {
        setPreferenceState(normalizeMotionPreference(event.newValue))
      }
    }
    window.addEventListener('storage', handleStorage)

    return () => {
      mediaQuery?.removeEventListener?.('change', handleSystemChange)
      window.removeEventListener('storage', handleStorage)
    }
  }, [])

  const enabled = resolveMotionEnabled({ preference, systemReducedMotion })

  useEffect(() => {
    applyMotionAttribute(enabled)
  }, [enabled])

  const setPreference = useCallback((next: MotionPreference) => {
    setPreferenceState(next)
    try {
      window.localStorage.setItem(MOTION_STORAGE_KEY, next)
    } catch {
      // 存储不可用时仅本次会话生效
    }
  }, [])

  const value = useMemo<MotionContextValue>(
    () => ({ preference, setPreference, enabled, systemReducedMotion }),
    [preference, setPreference, enabled, systemReducedMotion],
  )

  return <MotionContext.Provider value={value}>{children}</MotionContext.Provider>
}

/** 读取动效状态与偏好更新方法 */
export function useMotion(): MotionContextValue {
  return useContext(MotionContext)
}
