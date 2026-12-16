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

import { useEffect, useState } from 'react'
import { cn } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'

/** 折叠/展开过渡时长(ms), 与下方 transition 的 duration 保持一致 */
export const COLLAPSE_DURATION_MS = 200

export type CollapsibleBlockProps = Readonly<{
  /** 是否展开 */
  expanded: boolean
  className?: string
  children: React.ReactNode
}>

/**
 * 带高度过渡的折叠容器(思考过程/执行过程共用)
 *
 * - 展开/收起统一通过 grid-template-rows 0fr↔1fr + opacity 过渡, 无需测量高度
 * - 收起动画结束后才卸载内容, 避免收起瞬间内容闪断
 * - 初始即收起时不渲染任何内容, 历史回放不会先撑开再收起
 */
export function CollapsibleBlock({ expanded, className, children }: CollapsibleBlockProps) {
  // 收起动画期间保留内容; 初始收起时为 false, 因此不会渲染
  const [keepMounted, setKeepMounted] = useState(expanded)
  const { enabled: motionEnabled } = useMotion()

  useEffect(() => {
    // 展开: 下一拍即保持挂载(用于后续收起动画); 收起: 等过渡结束后再卸载。
    // 定时器内更新状态, 避免在 effect 同步 setState 造成级联渲染
    const timer = window.setTimeout(
      () => setKeepMounted(expanded),
      expanded ? 0 : COLLAPSE_DURATION_MS
    )
    return () => window.clearTimeout(timer)
  }, [expanded])

  return (
    <div
      aria-hidden={!expanded}
      className={cn(
        'grid overflow-hidden transition-[grid-template-rows,opacity] duration-200 ease-out motion-reduce:transition-none',
        motionEnabled && 'motion-collapse',
        expanded ? 'grid-rows-[1fr] opacity-100' : 'grid-rows-[0fr] opacity-0',
        className
      )}
    >
      <div className="min-h-0 overflow-hidden">
        {expanded || keepMounted ? children : null}
      </div>
    </div>
  )
}
