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
import { cn } from '@/lib/utils'
import { CheckIcon, ChevronDown, Copy, Languages, Loader2, Sparkles, XCircle } from 'lucide-react'
import { ToolUse } from '@/components/chat/tool-use'
import { getFriendlyToolLabel } from '@/components/chat/tool-use/utils'
import { ErrorCard } from '@/components/chat/error-card'
import { AskUserCard } from '@/components/chat/ask-user-card'
import { AttachmentsMessage } from '@/components/chat/attachments-message'
import { LocalFilesMessage } from '@/components/chat/local-files-message'
import { UploadedFilesMessage } from '@/components/chat/uploaded-files-message'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { ThoughtBlock } from '@/components/chat/thought-block'
import { CollapsibleBlock } from '@/components/chat/collapsible-block'
import { toast } from 'sonner'
import { copyTextToClipboard } from '@/lib/ui/clipboard'
import { useMotion } from '@/providers/motion-provider'
import { useI18n } from '@/i18n/provider'
import type { ToolEvent, SessionFile } from '@/lib/api/types'
import { type TimelineItem, type AttachmentFile, eventTsToMs, getToolTimeLabel, resolveAttachmentStatus } from '@/lib/session/session-events'
import { sanitizeSandboxPathDisplay } from '@/lib/local/sandbox-path'

/** 时间戳(毫秒) → 本地时钟 HH:mm */
function formatClockTime(ms: number): string {
  const d = new Date(ms)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

/**
 * 消息底部操作条: 时间 + 复制
 *
 * 可见性由调用方决定(提问侧悬停才显示, 回答侧常显), 因此这里始终占位
 * (h-6), 仅切换透明度, 避免 hover 时布局跳动。
 */
function MessageFooter({
  text,
  timestamp,
  badge,
  className,
}: {
  /** 复制目标文本 */
  text: string
  /** 事件时间戳(秒级或毫秒级 Unix 时间戳, 缺失/null 则不显示时间) */
  timestamp: unknown
  /** 模型徽标(U11: 本轮实际使用的模型名; 缺失不渲染) */
  badge?: string
  className?: string
}) {
  const [copied, setCopied] = useState(false)
  const { t } = useI18n()
  // 连续点击时后一次需取消前一次的复位定时器
  const resetTimerRef = useRef<number | null>(null)

  const ts = eventTsToMs(timestamp)
  const timeLabel = ts === null ? undefined : formatClockTime(ts)

  const handleCopy = useCallback(async () => {
    const ok = await copyTextToClipboard(text)
    if (!ok) {
      toast.error(t('chat.message.copyFailed'))
      return
    }
    setCopied(true)
    if (resetTimerRef.current !== null) window.clearTimeout(resetTimerRef.current)
    resetTimerRef.current = window.setTimeout(() => setCopied(false), 1500)
  }, [text, t])

  return (
    <div className={cn('flex h-6 items-center gap-1 text-xs text-muted-foreground', className)}>
      {badge && (
        <span className="max-w-40 truncate rounded bg-muted px-1.5 py-0.5 text-[10px]">
          {badge}
        </span>
      )}
      {timeLabel && <span className="tabular-nums">{timeLabel}</span>}
      <button
        type="button"
        onClick={handleCopy}
        aria-label={copied ? t('chat.message.copied') : t('chat.message.copyContent')}
        title={copied ? t('chat.message.copied') : t('chat.message.copy')}
        className="inline-flex size-6 shrink-0 cursor-pointer items-center justify-center rounded-md outline-none transition-colors hover:bg-accent hover:text-foreground"
      >
        {copied ? <CheckIcon size={13} /> : <Copy size={13} />}
      </button>
    </div>
  )
}


export type ChatMessageProps = Readonly<{
  className?: string
  item: TimelineItem
  /** thought 项专用: 该块之后是否存在 step/tool/assistant(触发延迟折叠) */
  hasFollowingAction?: boolean
  /** thought 项专用: 是否为运行中会话的当前活跃思考块(最后一个 thought 项)。
   *  true=运行中会话"正在思考中"上面那条思考,默认展开不折叠,用户切换到运行中会话时直接看到当前思考 */
  isActiveThought?: boolean
  /** thought/step 项专用: 整轮执行已结束(会话完成), 强制折叠过程内容, 只保留最终输出 */
  processCompleted?: boolean
  /** thought/step 项专用: 该轮是否正在执行(折叠标题亮光动效仅执行中显示) */
  executing?: boolean
  /** step 项专用: 详细展示模式(执行中自动展开工具明细; 缺省 false = 现状) */
  autoExpandRunning?: boolean
  /** 会话文件真相源(files API+file事件维护): 附件卡片按filepath解析最新同步状态 */
  sessionFiles?: SessionFile[]
  onViewAllFiles?: () => void
  onFileClick?: (file: AttachmentFile) => void
  onToolClick?: (tool: ToolEvent) => void
  /** error项专用: 重试本轮回调(item.retryable时渲染按钮) */
  onRetry?: () => void
  /** U1: 从这里继续(分叉会话+继续指令) */
  onResume?: () => void
  /** U1: 换个方式重新发起(预填文本; approvalMode 仅"只读模式重试"携带) */
  onChangeApproach?: (text: string, approvalMode?: string) => void
  /** P1-3: 失败后的结构化"换路子"分支开关 */
  approachPresets?: boolean
  /** U1: 末轮用户消息("换个方式"对话框预填) */
  lastUserMessage?: string
  /** U1: 前端功能开关(工具失败内联卡 / 模型徽标 / 反问候选答案) */
  uiFeatures?: { failureCard: boolean; modelChatSelector?: boolean; askUserOptions?: boolean }
  /** assistant项专用: 提炼为技能回调(用户主动触发, 仅生成草稿) */
  onExtractSkill?: (item: Extract<TimelineItem, { kind: 'assistant' }>) => void
  /** assistant提问项专用: 提交用户选择的回答(缺省=历史/只读, 卡片不可交互) */
  onAskAnswer?: (answer: string) => void | Promise<void>
}>

function ToolRow({
  className,
  timeLabel,
  children,
}: {
  className?: string
  timeLabel?: string
  children: React.ReactNode
}) {
  const [hovered, setHovered] = useState(false)
  const { t } = useI18n()
  return (
    <div
      className={cn(
        'flex items-center justify-between gap-2 mt-3 w-full min-w-0',
        className
      )}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      <div className="min-w-0 flex-shrink-0">{children}</div>
      <span
        className={cn(
          'flex-shrink-0 text-xs text-muted-foreground min-w-[2.5rem] text-right transition-opacity duration-150',
          hovered ? 'opacity-100' : 'opacity-0'
        )}
      >
        {timeLabel ?? t('common.justNow')}
      </span>
    </div>
  )
}

export function ChatMessage({
  className,
  item,
  hasFollowingAction,
  isActiveThought,
  processCompleted,
  executing,
  autoExpandRunning = false,
  sessionFiles,
  onViewAllFiles,
  onFileClick,
  onToolClick,
  onRetry,
  onResume,
  onChangeApproach,
  approachPresets,
  lastUserMessage,
  uiFeatures,
  onExtractSkill,
  onAskAnswer,
}: ChatMessageProps) {
  const { enabled: motionEnabled } = useMotion()
  const { t } = useI18n()

  if (item.kind === 'user') {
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
                    className="rounded bg-muted px-1.5 py-0.5 font-mono text-[11px] text-foreground"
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

  if (item.kind === 'assistant') {
    // U4 群聊: 按事件携带的 Bot 身份渲染名称/头像;失败态用红色边框与徽标明确区分,
    // 绝不渲染成空正文(失败原因缺失时给出兜底文案)
    const botName = typeof item.data.bot_name === 'string' ? item.data.bot_name.trim() : ''
    const botAvatar = typeof item.data.bot_avatar_url === 'string' ? item.data.bot_avatar_url.trim() : ''
    const botFailed = item.data.bot_status === 'failed'
    const botError = typeof item.data.bot_error === 'string' ? item.data.bot_error.trim() : ''
    const messageText = item.data.message ?? ''
    const displayText = botFailed ? (botError || messageText || t('chat.message.memberFailedNoReason')) : messageText
    return (
      <div
        className={cn(
          'flex flex-col gap-2 w-full group mt-3',
          motionEnabled && 'motion-message-assistant',
          className
        )}
      >
        {/* U4 群聊: 仅当事件携带 Bot 身份时渲染成员名称/头像与失败态;
            普通会话的智能体名称与该轮执行时长统一由轮次标题行展示 */}
        {botName && (
          <div className="flex items-center justify-between h-7 group">
            <div
              className={cn(
                'flex items-center justify-center gap-1.5',
                botFailed ? 'text-destructive' : 'text-foreground'
              )}
            >
              {botAvatar ? (
                // eslint-disable-next-line @next/next/no-img-element -- Bot 头像为运行时配置的远程地址, 无法走 next/image 静态优化
                <img
                  src={botAvatar}
                  alt={botName}
                  className="size-5 shrink-0 rounded-full object-cover"
                />
              ) : (
                <Languages size={18} />
              )}
              <span>{botName}</span>
              {botFailed && (
                <span className="rounded bg-destructive/10 px-1.5 py-0.5 text-[11px] font-medium text-destructive">
                  {t('chat.message.executionFailed')}
                </span>
              )}
            </div>
          </div>
        )}
        {botFailed ? (
          <div
            role="alert"
            className="rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-sm text-destructive"
          >
            <div className="mb-1 font-medium">
              {botName ? t('chat.message.memberFailedNamed', { name: botName }) : t('chat.message.memberFailed')}
            </div>
            <div className="whitespace-pre-wrap break-words">{displayText}</div>
          </div>
        ) : item.data.is_ask === true && uiFeatures?.askUserOptions ? (
          // 模型反问: 显式问答卡(问题 + 候选答案 + 自定义回答), 避免用户漏看提问
          <AskUserCard
            question={messageText}
            options={item.data.ask_options}
            onAnswer={onAskAnswer}
          />
        ) : (
          <div className="max-w-none p-0 m-0 text-foreground">
            <MarkdownContent content={messageText} />
          </div>
        )}
        {/* 回答侧: 时间与复制常显; U11 附带本轮模型徽标(开关关闭/旧数据不渲染) */}
        <MessageFooter
          text={displayText}
          timestamp={item.data.created_at}
          badge={
            uiFeatures?.modelChatSelector && typeof item.data.model_name === 'string'
              ? item.data.model_name.trim() || undefined
              : undefined
          }
        />
        {/* 技能提炼问询: 仅在本轮最终答案且后端轻量LLM判定"值得沉淀"时展示
            (问候/常识问答/一次性事实不提示; 判定见后端 skill_suggestion 事件) */}
        {onExtractSkill && item.suggestExtract === true && item.data.is_final === true && (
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
              onClick={() => onExtractSkill(item)}
              aria-label={t('chat.message.extractSkillAria')}
              title={t('chat.message.extractSkillTitle')}
              className="inline-flex h-7 shrink-0 cursor-pointer items-center gap-1 rounded-md border border-primary/30 bg-background px-2.5 text-xs font-medium text-primary outline-none transition-colors hover:bg-primary/10 focus-visible:ring-2 focus-visible:ring-ring"
            >
              <Sparkles size={13} />
              {t('chat.message.extractSkill')}
            </button>
          </div>
        )}
        {/* 手动兜底: 自动判定未触发的轮次, 最终回答仍保留轻量"存为技能"入口,
            避免好流程因模型判定保守而无法沉淀 */}
        {onExtractSkill &&
          item.suggestExtract !== true &&
          item.data.is_final === true &&
          (item.data.message ?? '').trim().length >= 40 && (
            <div className="mt-1 flex">
              <button
                type="button"
                onClick={() => onExtractSkill(item)}
                aria-label={t('chat.message.saveAsSkillAria')}
                title={t('chat.message.saveAsSkillTitle')}
                className="inline-flex h-6 cursor-pointer items-center gap-1 rounded-full border border-border/70 px-2 text-xs text-muted-foreground outline-none transition-colors hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
              >
                <Sparkles size={12} />
                {t('chat.message.saveAsSkill')}
              </button>
            </div>
          )}
      </div>
    )
  }

  if (item.kind === 'thought') {
    return <ThoughtBlock data={item.data} hasFollowingAction={hasFollowingAction} isActive={isActiveThought} processCompleted={processCompleted} executing={executing} className={className} />
  }

  if (item.kind === 'tool') {
    return (
      <ToolRow
        className={cn(className, motionEnabled && 'motion-fade-up')}
        timeLabel={item.timeLabel}
      >
        <ToolUse data={item.data} onClick={onToolClick ? () => onToolClick(item.data) : undefined} />
      </ToolRow>
    )
  }

  if (item.kind === 'step') {
    return (
      <StepBlock
        stepItem={item}
        processCompleted={processCompleted}
        executing={executing}
        autoExpandRunning={autoExpandRunning}
        className={className}
        onToolClick={onToolClick}
        showToolFailureCard={uiFeatures?.failureCard === true}
        onRetry={onRetry}
      />
    )
  }

  if (item.kind === 'attachments') {
    // 按filepath从会话files真相源解析最新同步状态(修复历史回放附件永远"同步中")
    const resolvedFiles = item.files.map((f) => resolveAttachmentStatus(f, sessionFiles))
    return (
      <div className={cn('mt-3', className)}>
        <AttachmentsMessage
          role={item.role}
          files={resolvedFiles}
          onViewAllFiles={item.role === 'assistant' ? onViewAllFiles : undefined}
          onFileClick={onFileClick}
        />
      </div>
    )
  }

  if (item.kind === 'local_files') {
    // 本轮Agent在本机打开过的文件(AQ): 桌面壳内一键快速打开入口
    return <LocalFilesMessage files={item.files} className={className} />
  }

  if (item.kind === 'uploaded_files') {
    // 本轮Agent交付到会话的附件(BE): web会话local_upload_file成功交付,
    // 按filepath从会话文件真相源解析实体, 点击走附件同款预览/下载链路
    return (
      <UploadedFilesMessage
        files={item.files}
        sessionFiles={sessionFiles}
        onFileClick={onFileClick}
        onViewAllFiles={onViewAllFiles}
        className={className}
      />
    )
  }

  if (item.kind === 'error') {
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

  return null
}

function StepBlock({
  stepItem,
  processCompleted = false,
  executing = false,
  autoExpandRunning = false,
  className,
  onToolClick,
  showToolFailureCard,
  onRetry,
}: {
  stepItem: Extract<TimelineItem, { kind: 'step' }>
  /** 整轮执行已结束(会话完成): 强制折叠执行过程, 只保留最终输出 */
  processCompleted?: boolean
  /** 该轮是否正在执行: 折叠标题的亮光动效仅执行中显示 */
  executing?: boolean
  /** 详细展示模式: 执行中的步骤自动展开工具明细(完成/整轮结束仍自动收起) */
  autoExpandRunning?: boolean
  className?: string
  onToolClick?: (tool: ToolEvent) => void
  /** U1: 工具失败内联卡开关(默认关闭=不渲染任何新增节点) */
  showToolFailureCard?: boolean
  /** U1: 内联卡"重试本轮" */
  onRetry?: () => void
}) {
  const { data, tools } = stepItem
  const { enabled: motionEnabled } = useMotion()
  const { t } = useI18n()
  const isFailed = data.status === 'failed'
  const isCompleted = data.status === 'completed' || isFailed
  // 执行过程默认折叠: 运行中也收起, 由用户手动展开; 完成后自动收起
  const [expanded, setExpanded] = useState(false)
  // 步骤完成或整轮执行结束时自动折叠(过渡动画由 CollapsibleBlock 承担);
  // 详细模式下执行中的步骤改为自动展开, 让工具内容无需点击即可查看
  useEffect(() => {
    if (isCompleted || processCompleted) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 执行结束自动收起的状态过渡,属合法模式
      setExpanded(false)
      return
    }
    if (autoExpandRunning) {
      setExpanded(true)
    }
  }, [isCompleted, processCompleted, autoExpandRunning])
  // 空描述兜底: 后端可能下发空description的step,显示默认文案让折叠按钮可识别
  // 沙箱路径净化: 剥离/home/ubuntu等绝对前缀,向用户展示相对路径(会话5d1d1967)
  const description = sanitizeSandboxPathDisplay(
    data.description || (isCompleted ? t('chat.message.stepCompleted') : t('chat.message.stepRunning')),
  )

  return (
    <div className={cn('flex flex-col mt-3', className)}>
      <div
        role="button"
        tabIndex={0}
        onClick={() => setExpanded(!expanded)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            setExpanded((prev) => !prev)
          }
        }}
        className="text-sm w-full cursor-pointer flex gap-2 justify-between group/header truncate text-foreground rounded-md hover:bg-accent transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <div className="flex flex-row gap-2 justify-start items-center truncate min-w-0 flex-1">
          {/* 步骤状态图标: 执行中转圈 / 已完成对勾 / 失败叉号 */}
          <span
            className={cn(
              'flex size-[18px] flex-shrink-0 items-center justify-center rounded-full border',
              isFailed
                ? 'border-destructive/30 bg-destructive/10 text-destructive'
                : isCompleted
                  ? 'border-emerald-500/25 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                  : 'border-primary/25 bg-primary/10 text-primary',
              isCompleted && motionEnabled && 'motion-pop',
            )}
          >
            {isFailed ? (
              <XCircle size={11} />
            ) : isCompleted ? (
              <CheckIcon size={11} />
            ) : (
              <Loader2 size={11} className="animate-spin" />
            )}
          </span>
          {/* 折叠态标题: 仅执行中显示高光从左到右循环扫过(与思考块标题一致) */}
          <div className={cn('truncate font-medium markdown-content min-w-0', !expanded && executing && 'thought-label-sweep')}>
            {description}
          </div>
          {/* 步骤进度: 后端按工具调用计数上报(0-100),执行中且已上报时展示百分比 */}
          {!isCompleted && typeof data.progress === 'number' && data.progress > 0 && data.progress < 100 && (
            <span className="flex-shrink-0 rounded-full bg-muted px-1.5 py-0.5 text-[11px] leading-none tabular-nums text-muted-foreground">
              {data.progress}%
            </span>
          )}
          <ChevronDown
            className={cn('flex-shrink-0 transition-transform duration-200 text-muted-foreground', expanded && 'rotate-180')}
          />
        </div>
      </div>
      {(() => {
        const allNotes = Array.isArray(data.notes) ? data.notes : [];
        // 尾部说明: 末次工具之后到达的说明(toolIndex>=tools.length,重试/收尾场景)
        const tailNotes = allNotes.filter((n) => n.toolIndex >= tools.length);
        return (
          <CollapsibleBlock expanded={expanded && (tools.length > 0 || allNotes.length > 0)}>
            <div className="flex">
              <div className="w-6 relative flex-shrink-0">
                <div className="absolute left-[7px] top-2 bottom-0 w-[1px] border-l border-dashed border-border" />
              </div>
              <div className="flex flex-col gap-3 flex-1 min-w-0 overflow-hidden pt-2">
                {tools.map((tool, idx) => {
                  // 在工具块上方穿插与其时刻对应的动作说明(与步骤标题同色同字号)
                  const notesHere = allNotes.filter((n) => n.toolIndex === idx);
                  return (
                    <div key={`${data.id}-toolgroup-${idx}`} className="flex flex-col gap-1">
                      {notesHere.length > 0 && (
                        <div className="flex flex-col gap-1">
                          {notesHere.map((n, ni) => (
                            <div
                              key={`${data.id}-note-${idx}-${ni}`}
                              className="text-sm leading-5 text-foreground break-words"
                            >
                              {n.text}
                            </div>
                          ))}
                        </div>
                      )}
                      <ToolRow
                        className={motionEnabled ? 'motion-fade-up' : undefined}
                        timeLabel={getToolTimeLabel(tool)}
                      >
                        <ToolUse data={tool} onClick={onToolClick ? () => onToolClick(tool) : undefined} />
                      </ToolRow>
                      {/* U1: 工具失败内联卡(受 failure_card 开关; 失败不得渲染成空态) */}
                      {showToolFailureCard && tool.status === 'called' && tool.success === false && (
                        <ErrorCard
                          error={t('chat.message.toolCallFailed', { tool: getFriendlyToolLabel(tool) })}
                          hint={t('chat.message.toolFailureHint')}
                          actions={[
                            { action: 'retry_turn' },
                            { action: 'copy_diagnostics' },
                          ]}
                          errorCode="TOOL_FAILED"
                          eventId={`${data.id}-tool-${idx}`}
                          onRetry={onRetry}
                        />
                      )}
                    </div>
                  );
                })}
                {tailNotes.length > 0 && (
                  <div className="flex flex-col gap-1">
                    {tailNotes.map((n, ni) => (
                      <div
                        key={`${data.id}-tailnote-${ni}`}
                        className="text-sm leading-5 text-foreground break-words"
                      >
                        {n.text}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </CollapsibleBlock>
        );
      })()}
    </div>
  )
}