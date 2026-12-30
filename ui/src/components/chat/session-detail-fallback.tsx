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
 * 会话详情占位视图
 *
 * 承载会话详情加载中(含初始消息乐观时间线)、加载失败与会话不存在三种占位态,
 * 保持原有布局、文案键与重试/重新登录操作。
 */
import type { ReactNode } from 'react'
import { CircleAlert, LogIn, RefreshCw } from 'lucide-react'
import { ChatMessage } from '@/components/chat/chat-message'
import { Button } from '@/components/ui/button'
import { useI18n } from '@/i18n/provider'
import type { TimelineItem } from '@/lib/session/session-events'

export type SessionDetailFallbackProps = Readonly<{
  loading: boolean
  error: Error | null
  hasInitialMessage?: boolean
  initialTimeline: TimelineItem[]
  onRetry: () => void
  onRelogin: () => void
  renderThinking: (fallbackText?: string) => ReactNode
}>

/**
 * 渲染会话详情加载/失败/空态占位
 *
 * Args:
 *   props: 加载态、错误对象、初始消息时间线与操作回调
 *
 * Returns:
 *   对应占位态的 JSX
 */
export function SessionDetailFallback({
  loading,
  error,
  hasInitialMessage,
  initialTimeline,
  onRetry,
  onRelogin,
  renderThinking,
}: SessionDetailFallbackProps) {
  const { t } = useI18n()
  if (loading) {
    // P7.1: 带初始消息时,详情加载期间即时渲染用户消息气泡 + 思考指示器,
    // 不再显示居中spinner(新会话首屏"只见思考中、不见我的消息"的观感问题)
    if (hasInitialMessage) {
      return (
        <div className="relative flex flex-col h-full flex-1 min-w-0 px-4">
          <div className="flex flex-col w-full gap-3 pt-3 mx-auto max-w-[768px]">
            {initialTimeline.map((item) => (
              <ChatMessage key={item.id} item={item} />
            ))}
            {renderThinking()}
            <div className="h-[140px]" />
          </div>
        </div>
      )
    }
    return (
      <div className="relative flex flex-col h-full flex-1 min-w-0 px-4 items-center justify-center">
        <p className="text-sm text-muted-foreground">{t('common.loading')}</p>
      </div>
    )
  }
  if (error) {
    return (
      <div className="relative flex flex-col h-full flex-1 min-w-0 px-4 items-center justify-center">
        <div
          role="alert"
          className="flex w-full max-w-sm flex-col items-center gap-3 rounded-xl border border-border bg-card px-6 py-8 text-center shadow-sm"
        >
          <span className="flex size-11 items-center justify-center rounded-full bg-destructive/10 text-destructive">
            <CircleAlert className="size-5" />
          </span>
          <div className="space-y-1">
            <p className="text-sm font-medium text-foreground">{t('chat.detail.loadFailed')}</p>
            <p className="text-xs leading-relaxed text-muted-foreground break-words">
              {error.message || t('chat.detail.networkError')}
            </p>
          </div>
          <div className="mt-1 flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={() => onRetry()} className="gap-1.5">
              <RefreshCw className="size-3.5" />
              {t('common.retry')}
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => onRelogin()}
              className="gap-1.5"
            >
              <LogIn className="size-3.5" />
              {t('chat.detail.relogin')}
            </Button>
          </div>
        </div>
      </div>
    )
  }
  return (
    <div className="relative flex flex-col h-full flex-1 min-w-0 px-4 items-center justify-center">
      <p className="text-sm text-muted-foreground">{t('chat.detail.sessionNotFound')}</p>
    </div>
  )
}
