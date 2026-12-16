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

import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { useI18n } from '@/i18n/provider'
import { cn } from '@/lib/utils'

export type ResizablePanelProps = Readonly<{
  children: ReactNode
  className?: string
  /** 宽度持久化键(不同面板场景可独立记忆宽度) */
  storageKey?: string
  /** 无本地记忆时的初始宽度(px) */
  defaultWidth?: number
}>

const DEFAULT_WIDTH = 600
const MIN_WIDTH = 360
/** 聊天主区保留的最小宽度(拖拽上限 = 视口宽 - 该值) */
const MAIN_AREA_MIN_WIDTH = 460
const HANDLE_WIDTH = 6
/** 拖拽停顿多久后把宽度同步到 React 状态并持久化(ms) */
const WIDTH_SYNC_IDLE_MS = 1000

/** SSR 无布局阶段: 用 useEffect 兜底, 避免 useLayoutEffect 服务端告警 */
const useIsomorphicLayoutEffect = typeof window !== 'undefined' ? useLayoutEffect : useEffect

/**
 * 右侧可拖拽伸缩面板(左缘拖拽手柄)
 *
 * 宽度约束[MIN_WIDTH, 视口-主区最小宽],pointer事件驱动拖拽,
 * localStorage持久化记忆用户偏好(会话间保持)。
 *
 * 性能策略:
 * - 拖拽中不触发 React 状态更新, 直接把宽度写到面板 DOM(按帧合并),
 *   避免每个 pointermove 都重渲染预览内容(图片/PDF/Markdown)导致卡顿
 * - 拖拽停顿超过 WIDTH_SYNC_IDLE_MS 或松开手柄后, 才把最终宽度同步到
 *   React 状态并写入 localStorage
 */
export function ResizablePanel({
  children,
  className,
  storageKey = 'preview-panel-width',
  defaultWidth = DEFAULT_WIDTH,
}: ResizablePanelProps) {
  const { t } = useI18n()
  const [width, setWidth] = useState(defaultWidth)
  const panelRef = useRef<HTMLDivElement>(null)
  const draggingRef = useRef(false)
  /** 当前视觉宽度(拖拽中即时生效, 供父组件重渲染后回写 DOM) */
  const liveWidthRef = useRef(defaultWidth)
  /** 待同步到状态的最新宽度(拖拽中只记录, 不触发渲染) */
  const pendingWidthRef = useRef<number | null>(null)
  /** pointermove 按帧合并, 避免高频触发布局 */
  const rafRef = useRef<number | null>(null)
  /** 停顿同步定时器 */
  const commitTimerRef = useRef<number | null>(null)

  useEffect(() => {
    liveWidthRef.current = width
  }, [width])

  // 初始恢复用户上次的宽度偏好
  useEffect(() => {
    const saved = Number(window.localStorage.getItem(storageKey))
    if (Number.isFinite(saved) && saved >= MIN_WIDTH) {
      liveWidthRef.current = saved
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 挂载后恢复本地宽度偏好, 保持SSR首屏宽度一致再调整
      setWidth(saved)
    }
  }, [storageKey])

  const maxWidth = useCallback(
    () => Math.max(MIN_WIDTH, window.innerWidth - MAIN_AREA_MIN_WIDTH),
    []
  )

  /** 拖拽中只写 DOM 宽度(下一帧生效), 不触发 React 重渲染 */
  const applyLiveWidth = useCallback((next: number) => {
    liveWidthRef.current = next
    pendingWidthRef.current = next
    if (rafRef.current !== null) return
    rafRef.current = window.requestAnimationFrame(() => {
      rafRef.current = null
      if (panelRef.current) {
        panelRef.current.style.width = `${liveWidthRef.current}px`
      }
    })
  }, [])

  /** 把最近一次拖拽宽度同步到状态 + localStorage */
  const commitWidth = useCallback(() => {
    if (commitTimerRef.current !== null) {
      window.clearTimeout(commitTimerRef.current)
      commitTimerRef.current = null
    }
    const target = pendingWidthRef.current
    if (target === null) return
    pendingWidthRef.current = null
    setWidth(target)
    window.localStorage.setItem(storageKey, String(target))
  }, [storageKey])

  /** 拖拽停顿计时: 连续移动时不断重置, 停止超过 1s 才同步宽度 */
  const scheduleCommit = useCallback(() => {
    if (commitTimerRef.current !== null) {
      window.clearTimeout(commitTimerRef.current)
    }
    commitTimerRef.current = window.setTimeout(() => {
      commitTimerRef.current = null
      commitWidth()
    }, WIDTH_SYNC_IDLE_MS)
  }, [commitWidth])

  const handlePointerDown = useCallback((e: React.PointerEvent) => {
    e.preventDefault()
    // 捕获指针: 拖拽经过 iframe/Pdf 预览等子文档时仍能持续收到 pointermove
    // (否则指针进入 iframe 后拖拽会中断, 表现为"只有标题附近能拖")
    try {
      e.currentTarget.setPointerCapture?.(e.pointerId)
    } catch {
      // 环境不支持指针捕获时忽略, 仍可通过 window 监听拖拽
    }
    draggingRef.current = true
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
  }, [])

  useEffect(() => {
    const handleMove = (e: PointerEvent) => {
      if (!draggingRef.current) return
      // 右侧面板: 宽度 = 视口右缘 - 指针横坐标
      const next = Math.min(maxWidth(), Math.max(MIN_WIDTH, window.innerWidth - e.clientX))
      applyLiveWidth(next)
      scheduleCommit()
    }
    const handleUp = () => {
      if (!draggingRef.current) return
      draggingRef.current = false
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current)
        rafRef.current = null
      }
      // 松手立即落在最终位置并同步(停顿同步可能在拖拽中已触发)
      if (panelRef.current) {
        panelRef.current.style.width = `${liveWidthRef.current}px`
      }
      commitWidth()
    }
    window.addEventListener('pointermove', handleMove)
    window.addEventListener('pointerup', handleUp)
    window.addEventListener('pointercancel', handleUp)
    return () => {
      window.removeEventListener('pointermove', handleMove)
      window.removeEventListener('pointerup', handleUp)
      window.removeEventListener('pointercancel', handleUp)
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current)
        rafRef.current = null
      }
      if (commitTimerRef.current !== null) {
        window.clearTimeout(commitTimerRef.current)
        commitTimerRef.current = null
      }
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
    }
  }, [applyLiveWidth, commitWidth, maxWidth, scheduleCommit])

  // 拖拽期间父组件(会话流式事件)也可能触发重渲染, 这里用当前拖拽宽度覆盖回 DOM, 避免回弹
  useIsomorphicLayoutEffect(() => {
    if (draggingRef.current && panelRef.current) {
      panelRef.current.style.width = `${liveWidthRef.current}px`
    }
  })

  return (
    <div
      ref={panelRef}
      className={cn('relative h-full flex-shrink-0', className)}
      style={{ width }}
    >
      {/* 左缘拖拽手柄: 悬停高亮提示可拖; 提升层级避免被预览内容覆盖 */}
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label={t('preview.resizable.handle')}
        onPointerDown={handlePointerDown}
        className={cn(
          'absolute left-0 top-0 z-20 h-full cursor-col-resize touch-none',
          'bg-transparent hover:bg-blue-500/60 active:bg-blue-500 transition-colors'
        )}
        style={{ width: HANDLE_WIDTH }}
      />
      <div className="h-full" style={{ paddingLeft: HANDLE_WIDTH }}>
        {children}
      </div>
    </div>
  )
}
