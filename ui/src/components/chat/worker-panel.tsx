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

/**
 * S1 Coordinator-Worker: 会话详情Worker进度折叠面板
 *
 * 按父会话聚合展示其全部Worker派生会话(独立事件流/沙箱/预算的并行子任务):
 * - 无Worker会话时零渲染(未启用/无委派时面板不占位)
 * - 存在执行中Worker时自动展开并按固定间隔轮询刷新(全部终态后停止轮询)
 * - 卡片: 标题/状态徽标/最新消息摘要(两行截断)
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { deferTask } from '@/lib/ui/defer'
import { cn } from '@/lib/utils'
import { Bot, CheckCircle2, ChevronDown, ChevronUp, Loader2 } from 'lucide-react'
import { sessionApi } from '@/lib/api/session'
import type { WorkerSession } from '@/lib/api/types'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'

/** Worker执行中状态集合(触发轮询刷新) */
const ACTIVE_STATUSES = new Set(['pending', 'running'])

/** 执行中Worker存在时的轮询间隔(毫秒) */
const REFRESH_INTERVAL_MS = 15000

export type WorkerPanelProps = Readonly<{
  className?: string
  /** 父(Coordinator)会话id */
  sessionId: string
}>

const STATUS_BADGES: Record<string, { labelKey: MessageKey; className: string }> = {
  pending: { labelKey: 'chat.status.pending', className: 'text-muted-foreground bg-muted' },
  running: { labelKey: 'chat.status.running', className: 'text-blue-600 bg-blue-50' },
  waiting: { labelKey: 'chat.status.waiting', className: 'text-amber-600 bg-amber-50' },
  completed: { labelKey: 'chat.status.completed', className: 'text-emerald-600 bg-emerald-50' },
}

export function WorkerPanel({ className, sessionId }: WorkerPanelProps) {
  const { t } = useI18n()
  const [workers, setWorkers] = useState<WorkerSession[]>([])
  const [isExpanded, setIsExpanded] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  // 当前会话标识: 丢弃切换会话后返回的旧请求结果,避免旧会话Worker串到新会话
  const sessionIdRef = useRef(sessionId)

  const refresh = useCallback(async () => {
    const requestSessionId = sessionId
    try {
      const data = await sessionApi.getWorkers(sessionId)
      if (sessionIdRef.current !== requestSessionId) return
      setWorkers(data.workers || [])
    } catch {
      // 拉取失败保持上次状态(下次轮询重试),不打扰主流程
    } finally {
      if (sessionIdRef.current === requestSessionId) setLoaded(true)
    }
  }, [sessionId])

  // 切换会话时清空上一个会话的Worker列表与展开状态(避免陈旧数据残留)
  // 渲染期按上一次的 sessionId 调整, 不用 effect 同步, 避免级联渲染
  const [renderedSessionId, setRenderedSessionId] = useState(sessionId)
  if (sessionId !== renderedSessionId) {
    setRenderedSessionId(sessionId)
    setWorkers([])
    setLoaded(false)
    setIsExpanded(false)
  }

  // 丢弃切换会话后返回的旧请求结果: ref 同步放在 effect 中
  useEffect(() => {
    sessionIdRef.current = sessionId
  }, [sessionId])

  const hasActive = workers.some((w) => ACTIVE_STATUSES.has(w.status))

  useEffect(() => {
    if (!sessionId) return
    deferTask(refresh)
  }, [sessionId, refresh])

  // 执行中Worker存在时轮询刷新;全部终态后停止(避免常驻定时器)
  useEffect(() => {
    if (!hasActive) {
      if (timerRef.current) {
        clearTimeout(timerRef.current)
        timerRef.current = null
      }
      return
    }
    timerRef.current = setTimeout(() => {
      void refresh()
    }, REFRESH_INTERVAL_MS)
    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current)
        timerRef.current = null
      }
    }
  }, [hasActive, refresh, workers.length])

  // 首次出现执行中Worker时自动展开(用户无需手动寻找)
  // 用"上一次的关键状态"在渲染期调整, 只有从非执行中切到执行中时才展开
  const autoExpandKey = hasActive && loaded ? 'active' : 'idle'
  const [renderedAutoExpandKey, setRenderedAutoExpandKey] = useState('idle')
  if (autoExpandKey !== renderedAutoExpandKey) {
    setRenderedAutoExpandKey(autoExpandKey)
    if (autoExpandKey === 'active') {
      setIsExpanded(true)
    }
  }

  // 无Worker会话: 零渲染(未启用委派的会话不占位)
  if (loaded && workers.length === 0) return null

  const completedCount = workers.filter((w) => w.status === 'completed').length

  return (
    <div className={cn('bg-card rounded-xl border', className)}>
      {/* 折叠状态 */}
      {!isExpanded && (
        <div
          className="flex flex-row items-center justify-between pr-3 cursor-pointer rounded-xl"
          onClick={() => setIsExpanded(true)}
        >
          <div className="flex min-w-0 flex-1 items-center gap-2.5 px-4 py-2 text-muted-foreground">
            {hasActive ? (
              <Loader2 size={16} className="animate-spin" />
            ) : (
              <Bot size={16} />
            )}
            <span className="truncate text-sm">
              {t('chat.worker.summary', { completed: completedCount, total: workers.length })}
            </span>
          </div>
          <div className="flex flex-shrink-0 items-center gap-2 py-2.5">
            <span className="text-xs text-muted-foreground">
              {completedCount} / {workers.length}
            </span>
            <ChevronUp className="text-foreground" size={16} />
          </div>
        </div>
      )}

      {/* 展开状态 */}
      {isExpanded && (
        <div className="px-4 py-3">
          <div
            className="mb-2 flex cursor-pointer items-center justify-between"
            onClick={() => setIsExpanded(false)}
          >
            <div className="flex items-center gap-2 text-sm font-medium">
              <Bot size={16} />
              {t('chat.worker.title')}
              <span className="text-xs font-normal text-muted-foreground">
                {t('chat.worker.progress', { completed: completedCount, total: workers.length })}
              </span>
            </div>
            <ChevronDown className="text-foreground" size={16} />
          </div>
          <div className="flex flex-col gap-2">
            {workers.map((w) => {
              const badge = STATUS_BADGES[w.status] ?? STATUS_BADGES.pending
              return (
                <div
                  key={w.session_id}
                  className="flex items-start gap-2 rounded-lg border bg-background/60 px-3 py-2"
                >
                  <div className="mt-0.5 flex-shrink-0">
                    {w.status === 'completed' ? (
                      <CheckCircle2 size={16} className="text-emerald-600" />
                    ) : (
                      <Loader2 size={16} className="animate-spin text-blue-600" />
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-sm font-medium">
                        {w.title || 'Worker'}
                      </span>
                      <span
                        className={cn(
                          'flex-shrink-0 rounded-full px-2 py-0.5 text-[10px]',
                          badge.className,
                        )}
                      >
                        {t(badge.labelKey)}
                      </span>
                    </div>
                    {w.latest_message && (
                      <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                        {w.latest_message}
                      </p>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}
