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
 * 本地待发送队列列表
 *
 * 展示运行中排队、等待逐条发送的消息(序号 + 内容), 位于输入框正上方;
 * 支持拖拽调整顺序、重新编辑(取出回填输入框)与删除; 队列为空时零渲染。
 */
import { useState } from 'react'
import { GripVertical, Pencil, X } from 'lucide-react'
import { useI18n } from '@/i18n/provider'
import type { SendQueueItem } from '@/hooks/use-session-send-queue'

export function QueuedSendList({
  items,
  onRemove,
  onEdit,
  onMove,
  className,
}: {
  items: SendQueueItem[]
  /** 删除一条 */
  onRemove: (id: string) => void
  /** 重新编辑: 取出该条并回填输入框 */
  onEdit: (id: string) => void
  /** 拖拽排序: 从 from 移到 to */
  onMove: (from: number, to: number) => void
  className?: string
}) {
  const { t } = useI18n()
  const [dragIndex, setDragIndex] = useState<number | null>(null)

  if (items.length === 0) return null

  return (
    <div className={`mb-2 rounded-lg border border-dashed border-border bg-muted/30 ${className ?? ''}`}>
      <div className="flex items-center gap-1.5 px-3 pt-2 text-[11px] text-muted-foreground">
        <span>{t('chat.sendQueue.title')}</span>
        <span>({items.length})</span>
      </div>
      <ol className="max-h-32 overflow-y-auto pb-1">
        {items.map((item, index) => (
          <li
            key={item.id}
            draggable
            onDragStart={() => setDragIndex(index)}
            onDragOver={(event) => {
              event.preventDefault()
              if (dragIndex === null || dragIndex === index) return
              onMove(dragIndex, index)
              setDragIndex(index)
            }}
            onDragEnd={() => setDragIndex(null)}
            className={`flex items-center gap-1.5 px-2 py-1 text-xs ${
              dragIndex === index ? 'opacity-60' : ''
            }`}
          >
            <GripVertical
              className="size-3 shrink-0 cursor-grab text-muted-foreground/60"
              aria-hidden
            />
            <span className="w-3 shrink-0 text-right tabular-nums text-muted-foreground">
              {index + 1}
            </span>
            <span className="min-w-0 flex-1 truncate text-foreground" title={item.text}>
              {item.text}
            </span>
            <button
              type="button"
              onClick={() => onEdit(item.id)}
              title={t('chat.sendQueue.edit')}
              aria-label={t('chat.sendQueue.edit')}
              className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              <Pencil className="size-3" />
            </button>
            <button
              type="button"
              onClick={() => onRemove(item.id)}
              title={t('chat.sendQueue.remove')}
              aria-label={t('chat.sendQueue.remove')}
              className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              <X className="size-3" />
            </button>
          </li>
        ))}
      </ol>
    </div>
  )
}
