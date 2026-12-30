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
 * 用户消息气泡渲染
 *
 * 展示用户提问正文、本轮实际使用的技能与悬停可见的底部操作条。
 */
import { Sparkles } from 'lucide-react'
import { cn } from '@/lib/utils'
import { useI18n } from '@/i18n/provider'
import { MessageFooter } from '@/components/chat/message-footer'
import type { TimelineItem } from '@/lib/session/session-events'

/** 用户时间线项 */
export type UserTimelineItem = Extract<TimelineItem, { kind: 'user' }>

/**
 * 渲染用户消息气泡
 *
 * Args:
 *   item: 用户时间线项
 *   motionEnabled: 是否启用入场动效
 *   className: 外层附加类名
 *
 * Returns:
 *  用户消息气泡节点
 */
export function UserMessage({
  item,
  motionEnabled,
  className,
}: {
  item: UserTimelineItem
  motionEnabled: boolean
  className?: string
}) {
  const { t } = useI18n()
  return (
    <div
      className={cn(
        'flex w-full flex-col items-end justify-end gap-1 group mt-3',
        motionEnabled && 'motion-message-user',
        className
      )}
    >
      <div className="flex max-w-[90%] relative flex-col gap-2 items-end group/msg">
        <div className="text-foreground relative flex flex-col items-start rounded-lg overflow-hidden bg-card p-3 border">
          <div className="whitespace-pre-wrap break-words">{item.data.message ?? ''}</div>
          {/* 本轮提问实际使用的技能(后端skill回执/技能指南成功加载) */}
          {item.usedSkills && item.usedSkills.length > 0 && (
            <div className="mt-2 flex flex-wrap items-center gap-1 border-t border-border/60 pt-2 text-xs text-muted-foreground">
              <Sparkles size={12} className="shrink-0 text-primary" />
              <span>{t('chat.message.usedSkills')}</span>
              {item.usedSkills.map((name) => (
                <span
                  key={name}
                  className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-foreground"
                >
                  {name}
                </span>
              ))}
            </div>
          )}
        </div>
        {/* 提问侧: 时间与复制仅在鼠标移入问题气泡时才显示 */}
        <MessageFooter
          text={item.data.message ?? ''}
          timestamp={item.data.created_at}
          className="opacity-0 transition-opacity group-hover/msg:opacity-100"
        />
      </div>
    </div>
  )
}
