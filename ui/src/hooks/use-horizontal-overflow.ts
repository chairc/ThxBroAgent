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

import { useCallback, useEffect, useRef, useState } from 'react'

/** 单次滚动距离: 至少 120px, 给窄屏留出可感知的步长 */
const MIN_SCROLL_DISTANCE_PX = 120
/** 单次滚动距离占可视宽度的比例 */
const SCROLL_DISTANCE_RATIO = 0.6

/**
 * 横向溢出检测与左右滚动控制
 *
 * 供窄屏下横向排列的按钮组复用: 测量容器是否溢出及左右是否还能滚动,
 * 并提供按方向滚动一屏的方法; 桌面端纵向布局可直接忽略返回的状态。
 *
 * Args:
 *   contentKey: 内容变化标识(通常是按钮数量), 变化后重新测量
 *
 * Returns:
 *   scrollRef: 绑定到横向滚动容器的 ref
 *   overflowing: 内容宽度是否超出容器
 *   canScrollLeft / canScrollRight: 左右是否还能继续滚动
 *   scrollBy: 按方向滚动一屏(动效关闭时瞬时跳转)
 */
export function useHorizontalOverflow<T extends HTMLElement = HTMLDivElement>(contentKey: number) {
  const scrollRef = useRef<T>(null)
  const [overflowing, setOverflowing] = useState(false)
  const [canScrollLeft, setCanScrollLeft] = useState(false)
  const [canScrollRight, setCanScrollRight] = useState(false)

  const updateScrollState = useCallback(() => {
    const element = scrollRef.current
    if (!element) return
    const maxScrollLeft = element.scrollWidth - element.clientWidth
    const nextOverflowing = maxScrollLeft > 1
    setOverflowing(nextOverflowing)
    setCanScrollLeft(nextOverflowing && element.scrollLeft > 1)
    setCanScrollRight(nextOverflowing && element.scrollLeft < maxScrollLeft - 1)
  }, [])

  useEffect(() => {
    const element = scrollRef.current
    if (!element) return

    // 首帧布局完成后再测量, 避免在 effect 内同步 setState
    const raf = requestAnimationFrame(updateScrollState)
    element.addEventListener('scroll', updateScrollState, { passive: true })
    window.addEventListener('resize', updateScrollState)

    const observer =
      typeof ResizeObserver !== 'undefined' ? new ResizeObserver(updateScrollState) : null
    observer?.observe(element)

    return () => {
      cancelAnimationFrame(raf)
      element.removeEventListener('scroll', updateScrollState)
      window.removeEventListener('resize', updateScrollState)
      observer?.disconnect()
    }
  }, [updateScrollState])

  // 按钮数量等变化后容器尺寸可能尚未稳定, 下一帧再测一次
  useEffect(() => {
    const raf = requestAnimationFrame(updateScrollState)
    return () => cancelAnimationFrame(raf)
  }, [contentKey, updateScrollState])

  const scrollBy = useCallback((direction: 'left' | 'right') => {
    const element = scrollRef.current
    if (!element) return
    const distance = Math.max(MIN_SCROLL_DISTANCE_PX, element.clientWidth * SCROLL_DISTANCE_RATIO)
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    element.scrollBy({
      left: direction === 'left' ? -distance : distance,
      behavior: reduceMotion ? 'auto' : 'smooth',
    })
  }, [])

  return { scrollRef, overflowing, canScrollLeft, canScrollRight, scrollBy }
}
