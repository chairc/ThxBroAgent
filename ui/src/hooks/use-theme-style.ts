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

import { useCallback } from 'react'
import { flushSync } from 'react-dom'
import { useMotion } from '@/providers/motion-provider'
import { useThemeStyle } from '@/providers/theme-style-provider'
import { applyThemeAttribute, type ThemeId } from '@/lib/ui/theme-registry'
import { runThemeTransition } from '@/lib/ui/theme-transition'

/**
 * 主题风格切换入口：动效开启时以交叉淡化换肤
 *
 * 属性写入必须在 View Transitions 的回调内同步完成，否则新快照仍是旧风格；
 * 状态广播用 flushSync 同步提交，保证快照里的选中态与新风格一致。
 * 与明暗切换共用同一条过渡通路，两者互不干扰。
 *
 * Returns:
 *   接收目标主题风格的切换函数
 */
export function useThemeStyleTransition(): (themeId: ThemeId) => void {
  const { setThemeId } = useThemeStyle()
  const { enabled } = useMotion()

  return useCallback(
    (themeId: ThemeId) => {
      runThemeTransition(
        () => {
          applyThemeAttribute(themeId)
          flushSync(() => setThemeId(themeId))
        },
        { animate: enabled },
      )
    },
    [setThemeId, enabled],
  )
}
