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

import { RefreshCw } from 'lucide-react'

import { cn } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'

export interface RefreshIconProps {
  /** 是否处于刷新中; 仅在界面动效开启时旋转 */
  spinning?: boolean
  className?: string
}

/**
 * 刷新图标
 *
 * 图标旋转属于界面动效, 统一受 `useMotion()` 门控:
 * 动效关闭时保持静止, 避免出现用户明确关闭的动画。
 */
export function RefreshIcon({ spinning = false, className }: RefreshIconProps) {
  const { enabled: motionEnabled } = useMotion()

  return (
    <RefreshCw
      aria-hidden
      className={cn(className, spinning && motionEnabled && 'animate-spin')}
    />
  )
}
