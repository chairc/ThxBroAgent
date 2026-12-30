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
import { cn } from '@/lib/utils'
import { CheckIcon, ChevronDown, Loader2, XCircle } from 'lucide-react'
import { ToolUse } from '@/components/chat/tool-use'
import { getFriendlyToolLabel } from '@/components/chat/tool-use/utils'
import { AssistantMessage } from '@/components/chat/assistant-message'
import { ErrorCard } from '@/components/chat/error-card'
import { ErrorMessage } from '@/components/chat/error-message'
import { UserMessage } from '@/components/chat/user-message'
import { AttachmentsMessage } from '@/components/chat/attachments-message'
import { LocalFilesMessage } from '@/components/chat/local-files-message'
import { UploadedFilesMessage } from '@/components/chat/uploaded-files-message'
import { ThoughtBlock } from '@/components/chat/thought-block'
import { CollapsibleBlock } from '@/components/chat/collapsible-block'
import { MessageFooter } from '@/components/chat/message-footer'
import { useMotion } from '@/providers/motion-provider'
import { useI18n } from '@/i18n/provider'
import type { ToolEvent, SessionFile } from '@/lib/api/types'
import { type TimelineItem, type AttachmentFile, getToolTimeLabel, resolveAttachmentStatus } from '@/lib/session/session-events'
import { sanitizeSandboxPathDisplay } from '@/lib/local/sandbox-path'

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

  if (item.kind === 'user') {
    return <UserMessage item={item} motionEnabled={motionEnabled} className={className} />
  }

  if (item.kind === 'assistant') {
    return (
      <AssistantMessage
        item={item}
        motionEnabled={motionEnabled}
        className={className}
        uiFeatures={uiFeatures}
        onExtractSkill={onExtractSkill}
        onAskAnswer={onAskAnswer}
        renderFooter={(text, badge) => (
          <MessageFooter text={text} timestamp={item.data.created_at} badge={badge} />
        )}
      />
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
    return (
      <ErrorMessage
        item={item}
        className={className}
        lastUserMessage={lastUserMessage}
        onRetry={onRetry}
        onResume={onResume}
        onChangeApproach={onChangeApproach}
        approachPresets={approachPresets}
      />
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
                  ? 'border-success-500/25 bg-success-500/10 text-success-600 dark:text-success-400'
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
            <span className="flex-shrink-0 rounded-full bg-muted px-1.5 py-0.5 text-xs leading-none tabular-nums text-muted-foreground">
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