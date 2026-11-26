'use client'

import type { ReactNode } from 'react'
import { useMotion } from '@/providers/motion-provider'

/**
 * 路由切换模板
 *
 * App Router 在每次导航时重新挂载 template, 因此可在挂载瞬间播放一次入场动画。
 * 仅包裹页面内容(侧栏在 layout 中, 不参与重绘), 保证导航时视觉连续。
 */
export default function Template({ children }: { children: ReactNode }) {
  const { enabled } = useMotion()

  return <div className={enabled ? 'motion-route h-full' : 'h-full'}>{children}</div>
}
