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

import { useEffect, useRef, useState } from 'react'
import { useMotion } from '@/providers/motion-provider'
import { cn } from '@/lib/utils'

/** marquee 滚动速度(px/s): 由单份文本宽度换算动画时长, 保证长短文本滚速一致 */
const MARQUEE_SPEED_PX_PER_SEC = 40
/** 动画时长下限: 防极短文本(刚超出一两个字)滚得飞快 */
const MARQUEE_MIN_DURATION_SEC = 4

/**
 * 超长文本悬停无缝滚动(marquee)
 *
 * 结构: 容器(overflow-hidden) > 轨道(w-max, 内含两份相同文本) > 两份 span。
 * 每份副本自带 pr-8, 使「一份宽度 W」= 文本 + 间距; 轨道整体平移 50%(即一份宽度)后,
 * 第二份恰好落在第一份原来的位置, 循环回跳时画面完全一致 → 无缝。
 *
 * 动画只在悬停期间存在: 移入从头开始连续滚动, 移出直接撤掉动画 → 立即复位到起点。
 * (不要改成 animation-play-state: paused —— 暂停会把轨道冻结在滚到一半的位移上,
 * 移开后文本会停在中间而不是回到开头。)
 *
 * 仅当文本真的溢出容器时才动; 溢出宽度由 ResizeObserver 测量(首次观测即回调, 故无需在
 * effect 体内同步测量)。溢出时容器加右侧渐隐 mask: marquee 结构无法再用 text-overflow
 * 省略号, 硬切会像渲染错误。
 */
export function HoverScrollText({ text, className }: { text: string; className?: string }) {
  const containerRef = useRef<HTMLSpanElement>(null)
  const trackRef = useRef<HTMLSpanElement>(null)
  const { enabled: motionEnabled } = useMotion()
  // 首份文本的 ref: 副本仅在溢出时才渲染, 故不能再用「轨道宽度 / 2」推算单份宽度
  const firstCopyRef = useRef<HTMLSpanElement>(null)
  const [overflowing, setOverflowing] = useState(false)
  const [hovered, setHovered] = useState(false)
  const [durationSec, setDurationSec] = useState(MARQUEE_MIN_DURATION_SEC)

  // 测量单份文本宽度(含副本间距)与容器可视宽度
  useEffect(() => {
    const container = containerRef.current
    const track = trackRef.current
    if (!container || !track) return
    // 测试环境(jsdom)可能未实现 ResizeObserver: 跳过测量, 保持静态文本。
    if (typeof ResizeObserver === 'undefined') return

    const ro = new ResizeObserver(() => {
      const firstCopy = firstCopyRef.current
      if (!firstCopy) return
      // 用首份文本的实测宽度(含 pr-8 间距)而非「轨道宽度 / 2」:
      // 副本只在溢出时才渲染, 轨道宽度法在短文本下会算成一半宽度而误判
      const oneCopyWidth = firstCopy.getBoundingClientRect().width
      setOverflowing(oneCopyWidth > container.clientWidth)
      setDurationSec(Math.max(MARQUEE_MIN_DURATION_SEC, oneCopyWidth / MARQUEE_SPEED_PX_PER_SEC))
    })
    ro.observe(container)
    ro.observe(track)
    return () => ro.disconnect()
    // 无需依赖 text: 文本变化会改变轨道尺寸, 由 ResizeObserver 自动触发重测
  }, [])

  return (
    <span
      ref={containerRef}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      className={cn('relative block overflow-hidden', className)}
      style={overflowing
        ? { maskImage: 'linear-gradient(to right, #000 calc(100% - 20px), transparent)' }
        : undefined}
    >
      <span
        ref={trackRef}
        className="flex w-max whitespace-nowrap"
        style={overflowing && hovered && motionEnabled
          ? { animation: `title-marquee ${durationSec}s linear infinite` }
          : undefined}
      >
        {/* 间距只在溢出时加: 它是无缝回绕的对齐基准, 不加时短文本的宽度判定才准确 */}
        <span ref={firstCopyRef} className={cn(overflowing && 'pr-8')}>{text}</span>
        {/* 副本仅在文本溢出时才渲染 —— 否则容器放得下两份, 短文本会并排显示两遍;
            它只用于滚动衔接, 故对读屏隐藏避免重复播报 */}
        {overflowing && <span className="pr-8" aria-hidden>{text}</span>}
      </span>
    </span>
  )
}
