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
 * 助手消息卡片渲染
 *
 * 承载助手时间线项的完整展示: 群聊 Bot 身份与失败态、模型反问卡或 Markdown 正文、
 * 本轮模型徽标以及技能提炼入口; 展示态判定抽为纯函数便于独立断言。
 */
import type { ReactNode } from 'react'
import { Languages, Sparkles } from 'lucide-react'
import { cn } from '@/lib/utils'
import { AskUserCard } from '@/components/chat/ask-user-card'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { useI18n } from '@/i18n/provider'
import type { ChatMessage } from '@/lib/api/types'
import type { TimelineItem } from '@/lib/session/session-events'

/** 助手时间线项 */
export type AssistantTimelineItem = Extract<TimelineItem, { kind: 'assistant' }>

/** 助手消息分支消费的前端功能开关 */
type AssistantUiFeatures = Readonly<{
  /** U11: 模型徽标开关 */
  modelChatSelector?: boolean
  /** 提问候选答案开关 */
  askUserOptions?: boolean
}>

/** 助手消息的 Bot 身份与失败态派生值 */
export type AssistantIdentity = Readonly<{
  /** 事件携带的 Bot 名称(去除首尾空白; 缺失为空串) */
  botName: string
  /** Bot 头像地址(去除首尾空白; 缺失为空串) */
  botAvatar: string
  /** Bot 执行是否失败 */
  botFailed: boolean
  /** Bot 失败原因(去除首尾空白; 缺失为空串) */
  botError: string
}>

/**
 * 解析助手消息携带的群聊 Bot 身份与失败态
 *
 * Args:
 *   data: 助手消息数据
 *
 * Returns:
 *   归一化后的 Bot 名称、头像、失败标记与失败原因
 */
export function resolveAssistantIdentity(data: ChatMessage): AssistantIdentity {
  return {
    botName: typeof data.bot_name === 'string' ? data.bot_name.trim() : '',
    botAvatar: typeof data.bot_avatar_url === 'string' ? data.bot_avatar_url.trim() : '',
    botFailed: data.bot_status === 'failed',
    botError: typeof data.bot_error === 'string' ? data.bot_error.trim() : '',
  }
}

/**
 * 解析助手消息展示文案
 *
 * 失败态优先展示失败原因, 缺失时回落正文与兜底文案; 非失败态直接使用正文
 *
 * Args:
 *   messageText: 助手正文
 *   identity: Bot 身份与失败态
 *   fallbackText: 失败且原因与正文均缺失时的兜底文案
 *
 * Returns:
 *   用于展示与复制的文案
 */
export function resolveAssistantDisplayText(
  messageText: string,
  identity: AssistantIdentity,
  fallbackText: string,
): string {
  if (!identity.botFailed) return messageText
  return identity.botError || messageText || fallbackText
}

/**
 * 解析助手消息的模型徽标
 *
 * Args:
 *   data: 助手消息数据
 *   modelChatSelector: 模型选择器开关
 *
 * Returns:
 *   模型名称徽标; 开关关闭或缺失模型名时为 undefined
 */
export function resolveAssistantModelBadge(
  data: ChatMessage,
  modelChatSelector: boolean | undefined,
): string | undefined {
  if (!modelChatSelector || typeof data.model_name !== 'string') return undefined
  return data.model_name.trim() || undefined
}

/** 助手消息的技能提炼入口形态 */
export type ExtractSkillPromptMode = 'suggested' | 'manual' | 'none'

/**
 * 判定助手最终回答应展示的技能提炼入口
 *
 * Args:
 *   item: 助手时间线项
 *   hasHandler: 是否提供技能提炼回调
 *
 * Returns:
 *   suggested=后端判定值得沉淀, manual=长回答兜底入口, none=不展示
 */
export function resolveExtractSkillPrompt(
  item: AssistantTimelineItem,
  hasHandler: boolean,
): ExtractSkillPromptMode {
  if (!hasHandler || item.data.is_final !== true) return 'none'
  if (item.suggestExtract === true) return 'suggested'
  if ((item.data.message ?? '').trim().length >= 40) return 'manual'
  return 'none'
}

/**
 * 助手消息顶部 Bot 身份行
 *
 * U4 群聊: 按事件携带的 Bot 身份渲染名称/头像与失败徽标;
 * 普通会话的智能体名称与该轮执行时长统一由轮次标题行展示
 */
function AssistantIdentityHeader({ identity }: { identity: AssistantIdentity }) {
  const { t } = useI18n()
  if (!identity.botName) return null
  return (
    <div className="flex items-center justify-between h-7 group">
      <div
        className={cn(
          'flex items-center justify-center gap-1.5',
          identity.botFailed ? 'text-destructive' : 'text-foreground'
        )}
      >
        {identity.botAvatar ? (
          // eslint-disable-next-line @next/next/no-img-element -- Bot 头像为运行时配置的远程地址, 无法走 next/image 静态优化
          <img
            src={identity.botAvatar}
            alt={identity.botName}
            className="size-5 shrink-0 rounded-full object-cover"
          />
        ) : (
          <Languages size={18} />
        )}
        <span>{identity.botName}</span>
        {identity.botFailed && (
          <span className="rounded bg-destructive/10 px-1.5 py-0.5 text-xs font-medium text-destructive">
            {t('chat.message.executionFailed')}
          </span>
        )}
      </div>
    </div>
  )
}

/**
 * 助手消息主体
 *
 * 失败态用红色边框与告警文案明确区分, 绝不渲染成空正文;
 * 反问开启时渲染显式问答卡, 其余渲染 Markdown 正文
 */
function AssistantContent({
  identity,
  messageText,
  displayText,
  data,
  uiFeatures,
  onAskAnswer,
}: {
  identity: AssistantIdentity
  messageText: string
  displayText: string
  data: ChatMessage
  uiFeatures?: AssistantUiFeatures
  onAskAnswer?: (answer: string) => void | Promise<void>
}) {
  const { t } = useI18n()
  // U4 群聊: 失败态用红色边框与徽标明确区分, 失败原因缺失时给出兜底文案
  if (identity.botFailed) {
    return (
      <div
        role="alert"
        className="rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-sm text-destructive"
      >
        <div className="mb-1 font-medium">
          {identity.botName ? t('chat.message.memberFailedNamed', { name: identity.botName }) : t('chat.message.memberFailed')}
        </div>
        <div className="whitespace-pre-wrap break-words">{displayText}</div>
      </div>
    )
  }
  // 模型反问: 显式问答卡(问题 + 候选答案 + 自定义回答), 避免用户漏看提问
  if (data.is_ask === true && uiFeatures?.askUserOptions) {
    return (
      <AskUserCard
        question={messageText}
        options={data.ask_options}
        onAnswer={onAskAnswer}
      />
    )
  }
  return (
    <div className="max-w-none p-0 m-0 text-foreground">
      <MarkdownContent content={messageText} />
    </div>
  )
}

/**
 * 技能提炼问询卡片
 *
 * 仅在本轮最终答案且后端轻量LLM判定"值得沉淀"时展示
 * (问候/常识问答/一次性事实不提示; 判定见后端 skill_suggestion 事件)
 */
function ExtractSkillSuggestion({ onExtract }: { onExtract: () => void }) {
  const { t } = useI18n()
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2.5 rounded-xl border border-primary/20 bg-primary/5 px-3 py-2.5">
      <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
        <Sparkles size={15} />
      </span>
      <div className="min-w-0 flex-1 text-xs">
        <p className="font-medium text-foreground">{t('chat.message.answerComplete')}</p>
        <p className="mt-0.5 leading-relaxed text-muted-foreground">
          {t('chat.message.extractSuggestion')}
        </p>
      </div>
      <button
        type="button"
        onClick={onExtract}
        aria-label={t('chat.message.extractSkillAria')}
        title={t('chat.message.extractSkillTitle')}
        className="inline-flex h-7 shrink-0 cursor-pointer items-center gap-1 rounded-md border border-primary/30 bg-background px-2.5 text-xs font-medium text-primary outline-none transition-colors hover:bg-primary/10 focus-visible:ring-2 focus-visible:ring-ring"
      >
        <Sparkles size={13} />
        {t('chat.message.extractSkill')}
      </button>
    </div>
  )
}

/**
 * 手动兜底"存为技能"入口
 *
 * 自动判定未触发的轮次, 最终回答仍保留轻量入口,
 * 避免好流程因模型判定保守而无法沉淀
 */
function ExtractSkillFallbackButton({ onExtract }: { onExtract: () => void }) {
  const { t } = useI18n()
  return (
    <div className="mt-1 flex">
      <button
        type="button"
        onClick={onExtract}
        aria-label={t('chat.message.saveAsSkillAria')}
        title={t('chat.message.saveAsSkillTitle')}
        className="inline-flex h-6 cursor-pointer items-center gap-1 rounded-full border border-border/70 px-2 text-xs text-muted-foreground outline-none transition-colors hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
      >
        <Sparkles size={12} />
        {t('chat.message.saveAsSkill')}
      </button>
    </div>
  )
}

export type AssistantMessageProps = Readonly<{
  /** 助手时间线项 */
  item: AssistantTimelineItem
  /** 动效开关 */
  motionEnabled: boolean
  className?: string
  /** U4 群聊 / U11 模型徽标 / 反问候选答案相关的前端开关 */
  uiFeatures?: AssistantUiFeatures
  /** assistant项专用: 提炼为技能回调(用户主动触发, 仅生成草稿) */
  onExtractSkill?: (item: AssistantTimelineItem) => void
  /** assistant提问项专用: 提交用户选择的回答(缺省=历史/只读, 卡片不可交互) */
  onAskAnswer?: (answer: string) => void | Promise<void>
  /**
   * 渲染消息底部操作条(时间/复制/可选模型徽标)
   *
   * Args:
   *   text: 复制目标文本
   *   badge: 本轮模型徽标, 缺失不渲染
   *
   * Returns:
   *   消息底部操作条元素
   */
  renderFooter: (text: string, badge?: string) => ReactNode
}>

/**
 * 助手消息卡片
 *
 * Args:
 *   props: 助手时间线项、动效开关、功能开关、回调与底部操作条渲染函数
 *
 * Returns:
 *   助手消息完整 JSX
 */
export function AssistantMessage({
  item,
  motionEnabled,
  className,
  uiFeatures,
  onExtractSkill,
  onAskAnswer,
  renderFooter,
}: AssistantMessageProps) {
  const { t } = useI18n()
  const identity = resolveAssistantIdentity(item.data)
  const messageText = item.data.message ?? ''
  const displayText = resolveAssistantDisplayText(
    messageText,
    identity,
    t('chat.message.memberFailedNoReason'),
  )
  const modelBadge = resolveAssistantModelBadge(item.data, uiFeatures?.modelChatSelector)
  const extractPrompt = resolveExtractSkillPrompt(item, Boolean(onExtractSkill))

  return (
    <div
      className={cn(
        'flex flex-col gap-2 w-full group mt-3',
        motionEnabled && 'motion-message-assistant',
        className
      )}
    >
      <AssistantIdentityHeader identity={identity} />
      <AssistantContent
        identity={identity}
        messageText={messageText}
        displayText={displayText}
        data={item.data}
        uiFeatures={uiFeatures}
        onAskAnswer={onAskAnswer}
      />
      {/* 回答侧: 时间与复制常显; U11 附带本轮模型徽标(开关关闭/旧数据不渲染) */}
      {renderFooter(displayText, modelBadge)}
      {extractPrompt === 'suggested' && onExtractSkill && (
        <ExtractSkillSuggestion onExtract={() => onExtractSkill(item)} />
      )}
      {extractPrompt === 'manual' && onExtractSkill && (
        <ExtractSkillFallbackButton onExtract={() => onExtractSkill(item)} />
      )}
    </div>
  )
}
