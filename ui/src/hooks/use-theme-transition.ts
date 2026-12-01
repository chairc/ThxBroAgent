'use client'

import { useCallback } from 'react'
import { flushSync } from 'react-dom'
import { useTheme } from 'next-themes'
import { useMotion } from '@/providers/motion-provider'
import { runThemeTransition } from '@/lib/ui/theme-transition'

/**
 * 主题切换入口：动效开启时以交叉淡化完成换肤
 *
 * next-themes 的 class 写入发生在 effect 中，必须用 flushSync 在快照回调内
 * 同步提交，否则 View Transitions 拍到的新快照仍是旧主题，表现为先硬切再播放。
 * 同一份逻辑供右上角主题按钮与设置面板外观项共用。
 *
 * Returns:
 *   接收目标主题的切换函数
 */
export function useThemeTransition(): (theme: string) => void {
  const { setTheme } = useTheme()
  const { enabled } = useMotion()

  return useCallback(
    (theme: string) => {
      runThemeTransition(
        () => {
          flushSync(() => setTheme(theme))
        },
        { animate: enabled },
      )
    },
    [setTheme, enabled],
  )
}
