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
