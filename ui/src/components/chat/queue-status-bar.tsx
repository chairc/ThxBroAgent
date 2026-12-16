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
import { ListOrdered, X } from 'lucide-react'

import { sessionQueueApi, type SessionQueueView } from '@/lib/api/session-queue'
import { useI18n } from '@/i18n/provider'
import { cn } from '@/lib/utils'

/** 排队状态轮询间隔(秒级可见即可, 非关键路径不做SSE) */
const POLL_INTERVAL_MS = 5_000

/**
 * 同会话排队状态条(P1-3)
 *
 * 只在有排队消息时渲染; 开关关闭时后端恒返回 enabled=false, 组件零展示。
 * 排队中的消息未落库, 故以轮询接口为唯一真相源, 保证执行/取消后自动消失。
 */
export function QueueStatusBar({
  sessionId,
  className,
}: {
  sessionId: string
  className?: string
}) {
  const [state, setState] = useState<SessionQueueView | null>(null)
  const [canceling, setCanceling] = useState<string | null>(null)
  const { t } = useI18n()

  useEffect(() => {
    let alive = true
    const tick = async () => {
      try {
        const data = await sessionQueueApi.get(sessionId)
        if (alive) setState(data)
      } catch {
        // 静默: 排队状态仅展示, 失败不打扰用户
      }
    }
    void tick()
    const timer = setInterval(tick, POLL_INTERVAL_MS)
    return () => {
      alive = false
      clearInterval(timer)
    }
  }, [sessionId])

  const cancel = async (itemId: string) => {
    setCanceling(itemId)
    try {
      await sessionQueueApi.cancelItem(sessionId, itemId)
      setState(await sessionQueueApi.get(sessionId))
    } catch {
      // 静默: 下一轮轮询会纠正状态
    } finally {
      setCanceling(null)
    }
  }

  if (!state?.enabled || state.items.length === 0) return null

  return (
    <div
      className={cn(
        'mb-2 flex flex-col gap-1 rounded-lg border border-border bg-muted/40 px-3 py-2 text-xs text-muted-foreground',
        className,
      )}
      role="status"
    >
      <div className="flex items-center gap-1.5 font-medium text-foreground">
        <ListOrdered size={13} className="shrink-0" />
        {t('chat.queue.count', { count: state.items.length })}
        <span className="font-normal text-muted-foreground">{t('chat.queue.hint')}</span>
      </div>
      {state.items.map((item) => (
        <div key={item.id} className="flex items-center gap-2">
          <span className="shrink-0 tabular-nums">{item.position}.</span>
          <span className="min-w-0 flex-1 truncate">{item.preview || t('chat.queue.emptyItem')}</span>
          <button
            type="button"
            aria-label={t('chat.queue.cancelAria')}
            disabled={canceling === item.id}
            onClick={() => void cancel(item.id)}
            className="shrink-0 rounded p-0.5 transition-colors hover:bg-accent hover:text-foreground disabled:opacity-50"
          >
            <X size={12} />
          </button>
        </div>
      ))}
    </div>
  )
}
