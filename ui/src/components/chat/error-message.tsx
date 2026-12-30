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
 * 错误消息渲染
 *
 * 字段齐备时渲染统一失败卡片, 否则回落结构化错误气泡(含技术详情与重试入口)。
 */
import { cn } from '@/lib/utils'
import { ErrorCard } from '@/components/chat/error-card'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { MessageFooter } from '@/components/chat/message-footer'
import { useI18n } from '@/i18n/provider'
import type { TimelineItem } from '@/lib/session/session-events'

/**
 * 渲染错误时间线项
 *
 * Args:
 *   item: 错误时间线项
 *   className: 外层附加类名
 *   lastUserMessage: 末轮用户消息("换个方式"对话框预填)
 *   onRetry: 重试本轮回调
 *   onResume: 从这里继续回调
 *   onChangeApproach: 换个方式重新发起回调
 *   approachPresets: 失败后的结构化"换路子"分支开关
 *
 * Returns:
 *  统一失败卡片或降级错误气泡节点
 */
export function ErrorMessage({
  item,
  className,
  lastUserMessage,
  onRetry,
  onResume,
  onChangeApproach,
  approachPresets,
}: {
  item: Extract<TimelineItem, { kind: 'error' }>
  className?: string
  lastUserMessage?: string
  onRetry?: () => void
  onResume?: () => void
  onChangeApproach?: (text: string, approvalMode?: string) => void
  approachPresets?: boolean
}) {
  const { t } = useI18n()
  // U1: 后端下发 hint/actions 时渲染统一失败卡片(原因/为什么/可点动作/技术详情);
  // 缺字段(旧事件或开关关闭)走下方原渲染, 保证与改动前逐行为一致。
  if (item.hint || (item.actions && item.actions.length > 0)) {
    return (
      <ErrorCard
        error={item.error}
        userMessage={item.userMessage}
        hint={item.hint}
        actions={item.actions ?? []}
        errorCode={item.errorCode}
        eventId={item.id}
        timestamp={item.timestamp}
        lastUserMessage={lastUserMessage}
        onRetry={onRetry}
        onResume={onResume}
        onChangeApproach={onChangeApproach}
        approachPresets={approachPresets}
        className={className}
      />
    )
  }
  // C1结构化错误: userMessage优先(面向用户中文文案), 技术原文折叠展示;
  // retryable时渲染"重试本轮"按钮(重发末轮用户消息)
  const displayText = item.userMessage || item.error
  return (
    <div
      className={cn('flex flex-col gap-2 w-full group mt-3', className)}
    >
      {/* 智能体名称由轮次标题行统一展示, 错误气泡内不再重复 */}
      <div className="max-w-none p-0 m-0 text-destructive">
        <MarkdownContent content={displayText} />
        {item.userMessage && item.userMessage !== item.error && (
          <details className="mt-2 text-xs text-destructive/70">
            <summary className="cursor-pointer select-none">{t('chat.message.technicalDetails')}</summary>
            <div className="mt-1 whitespace-pre-wrap break-words">{item.error}</div>
          </details>
        )}
      </div>
      {item.retryable && onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="self-start rounded-md border px-3 py-1.5 text-sm text-destructive hover:bg-destructive/10 transition-colors cursor-pointer"
        >
          {t('chat.message.retryTurn')}
        </button>
      )}
      {/* 错误回答同属回答侧: 时间与复制常显 */}
      <MessageFooter text={displayText} timestamp={item.timestamp} />
    </div>
  )
}
