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
 * 会话详情对话主区
 *
 * 渲染消息时间线滚动区（群协作面板、空状态、轮次编排、交付凭据、完成核对、
 * 思考指示器与一键到底）与底部计划/输入区（只读提示、并行派活、排队条与输入框）；
 * 时间线轮次编排与展示态判定的纯函数同置本模块，便于独立断言。
 */
import type { ReactNode, RefObject } from 'react'
import {
  ArrowDown,
  CheckCircle2,
  Clock,
  Languages,
  Loader2,
  Lock,
  MessageSquare,
  type LucideIcon,
} from 'lucide-react'
import { toast } from 'sonner'
import { ChatInput, type ChatInputRef } from '@/components/chat/chat-input'
import { ModelPicker } from '@/components/chat/model-picker'
import { ParallelDispatchBar } from '@/components/chat/parallel-dispatch-bar'
import { QueueStatusBar } from '@/components/chat/queue-status-bar'
import { QueuedSendList } from '@/components/chat/queued-send-list'
import { ProcessGroup } from '@/components/chat/process-group'
import { GroupCollaborationPanel } from '@/components/chat/group-collaboration-panel'
import { CompletionCheckBar } from '@/components/chat/completion-check'
import { DeliveryEvidenceCard } from '@/components/chat/delivery-evidence-card'
import { PlanPanel } from '@/components/chat/plan-panel'
import { WorkerPanel } from '@/components/chat/worker-panel'
import { getToolKind } from '@/components/chat/tool-use/utils'
import type { UiFeatures } from '@/lib/api/features'
import type { FileInfo, PlanStep, SessionStatus, ToolEvent } from '@/lib/api/types'
import type { LocalScopePrefs } from '@/lib/local/local-scope'
import type { ChatSendMode } from '@/lib/ui/chat-flow-prefs'
import type { GroupCollaboration } from '@/lib/chat/group-collaboration'
import type { CompletionCheck } from '@/lib/session/completion-check'
import type { DeliveryEvidence, DeliveryItemKind } from '@/lib/session/delivery-evidence'
import type { TimelineItem } from '@/lib/session/session-events'
import type { SendQueueItem } from '@/hooks/use-session-send-queue'
import { useMotion } from '@/providers/motion-provider'
import { useAppSettings } from '@/providers/app-settings-provider'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { cn } from '@/lib/utils'

/** 轮次状态徽标样式: 图标 + 文案键 + 配色(执行中/等待输入/准备中/已完成) */
const ROUND_STATUS_META: Record<
  SessionStatus,
  { labelKey: MessageKey; className: string; icon: LucideIcon; spinning?: boolean }
> = {
  pending: {
    labelKey: 'chat.status.pending',
    className: 'border-border bg-muted text-muted-foreground',
    icon: Loader2,
    spinning: true,
  },
  running: {
    labelKey: 'chat.status.running',
    className: 'border-primary/20 bg-primary/10 text-primary',
    icon: Loader2,
    spinning: true,
  },
  waiting: {
    labelKey: 'chat.status.waiting',
    className: 'border-warning-500/25 bg-warning-500/10 text-warning-600 dark:text-warning-400',
    icon: Clock,
  },
  completed: {
    labelKey: 'chat.status.completed',
    className: 'border-success-500/25 bg-success-500/10 text-success-600 dark:text-success-400',
    icon: CheckCircle2,
  },
}

/** 轮次标题数据: 该轮状态 + 执行时长 */
export type RoundHeaderInfo = { status: SessionStatus; duration: string }

/** 时间线渲染单元: 单个时间线项, 轮次标题, 或多条回复时聚合出的"执行过程"总折叠条 */
export type TimelineUnit =
  | { kind: 'single'; item: TimelineItem; index: number; executing?: boolean }
  | { kind: 'round-header'; id: string; status: SessionStatus | null; duration: string | null }
  /** 该轮被用户打断: 在轮次末尾标注「该对话已打断」 */
  | { kind: 'interrupted'; id: string }
  | {
      kind: 'process-group'
      id: string
      items: Array<{ item: TimelineItem; index: number }>
      /** 被折叠的中间回复条数(不含最终总结) */
      replyCount: number
      /** 被折叠的步骤数 */
      stepCount: number
      /** 该轮已结束(历史轮次/会话完成): 总折叠条默认收起 */
      collapsed: boolean
      /** 该轮是否正在执行: 折叠标题的亮光动效仅执行中显示 */
      executing: boolean
    }

/**
 * 从 timeline 中找到最后一个非 message 类型的工具事件
 *
 * Args:
 *   timeline: 时间线项列表
 *
 * Returns:
 *   最新的非 message 工具事件; 不存在时为 null
 */
export function findLatestTool(timeline: TimelineItem[]): ToolEvent | null {
  for (let i = timeline.length - 1; i >= 0; i--) {
    const item = timeline[i]
    if (item.kind === 'tool' && getToolKind(item.data) !== 'message') {
      return item.data
    }
    if (item.kind === 'step' && item.tools.length > 0) {
      for (let j = item.tools.length - 1; j >= 0; j--) {
        if (getToolKind(item.tools[j]) !== 'message') {
          return item.tools[j]
        }
      }
    }
  }
  return null
}

/**
 * 轮次起点: 用户提问及其附件不参与过程折叠
 *
 * Args:
 *   item: 时间线项
 *
 * Returns:
 *   是否为轮次起点
 */
export function isRoundStart(item: TimelineItem): boolean {
  return item.kind === 'user' || (item.kind === 'attachments' && item.role === 'user')
}

/**
 * 按"轮次 + 回复条数"编排渲染单元
 *
 * - 每轮回复最上方插入标题行(昵称(运行时配置) + 该轮执行总时长)
 * - 同一轮提问内存在多条助手回复时, 只保留最后一条总结性回复,
 *   其余内容(中间回复、思考、步骤、工具)收进一个"执行过程"总折叠条
 * - 后续仍有提问(历史轮次)或会话已结束时该折叠条默认收起
 *
 * Args:
 *   timeline: 时间线项列表
 *   processCompleted: 整轮执行是否已结束
 *   roundHeaders: 与时间线轮次同序的标题数据
 *   activeRoundIndex: 当前执行中的轮次下标, 无则为 -1
 *   interruptedRounds: 被用户打断的轮次下标集合
 *
 * Returns:
 *   按渲染顺序排列的渲染单元列表
 */
export function buildTimelineUnits(
  timeline: TimelineItem[],
  processCompleted: boolean,
  roundHeaders: Array<RoundHeaderInfo | null>,
  activeRoundIndex: number,
  interruptedRounds: ReadonlySet<number>,
): TimelineUnit[] {
  const units: TimelineUnit[] = []
  // 轮次下标与 roundHeaders 对齐(user 项切分轮次); 首个 user 之前的内容不携带状态/耗时
  let roundIndex = -1
  let i = 0
  while (i < timeline.length) {
    const item = timeline[i]
    if (item.kind === 'user') {
      roundIndex += 1
      units.push({ kind: 'single', item, index: i })
      i += 1
      continue
    }
    if (isRoundStart(item)) {
      units.push({ kind: 'single', item, index: i })
      i += 1
      continue
    }
    // 收集本轮内容(到下一个轮次起点之前)
    const round: Array<{ item: TimelineItem; index: number }> = []
    let j = i
    while (j < timeline.length && !isRoundStart(timeline[j])) {
      round.push({ item: timeline[j], index: j })
      j += 1
    }
    // 该轮是否正在执行(仅最后一轮且会话推进中): 折叠标题亮光动效只在此时显示
    // 被打断的轮次即使会话仍在推进, 也不再显示任何执行动效
    const executing =
      roundIndex >= 0 && roundIndex === activeRoundIndex && !interruptedRounds.has(roundIndex)
    // 回复内容最上方: 智能体名称 + 该轮状态与执行总时长
    const header = roundIndex >= 0 ? (roundHeaders[roundIndex] ?? null) : null
    units.push({
      kind: 'round-header',
      id: `round-header-${round[0].item.id}`,
      status: header?.status ?? null,
      duration: header?.duration ?? null,
    })
    // 最后一条助手回复=该轮总结; 仅当存在多条回复时才折叠其余内容
    let lastAssistant = -1
    let assistantCount = 0
    for (let k = 0; k < round.length; k++) {
      if (round[k].item.kind === 'assistant') {
        assistantCount += 1
        lastAssistant = k
      }
    }
    if (assistantCount >= 2 && lastAssistant > 0) {
      const grouped = round.slice(0, lastAssistant)
      const kept = round.slice(lastAssistant)
      units.push({
        kind: 'process-group',
        id: `process-group-${grouped[0].item.id}`,
        items: grouped,
        replyCount: grouped.filter((g) => g.item.kind === 'assistant').length,
        stepCount: grouped.filter((g) => g.item.kind === 'step').length,
        collapsed: processCompleted || j < timeline.length,
        executing,
      })
      units.push(...kept.map((r) => ({ kind: 'single' as const, item: r.item, index: r.index, executing })))
    } else {
      units.push(...round.map((r) => ({ kind: 'single' as const, item: r.item, index: r.index, executing })))
    }
    // 该轮被打断: 在轮次末尾(下一条提问之前)标注, 后续消息自然排在标记之后
    if (roundIndex >= 0 && interruptedRounds.has(roundIndex)) {
      units.push({ kind: 'interrupted', id: `interrupted-${round[0].item.id}` })
    }
    i = j
  }
  return units
}

/**
 * 判断是否展示思考/等待指示器
 *
 * 运行中、等待输入的会话, 以及流式收尾与初始消息发送窗口都展示;
 * 被打断的轮次不再展示任何加载/思考动效。
 *
 * Args:
 *   input: 会话状态、时间线长度与打断标记
 *
 * Returns:
 *   是否展示指示器
 */
export function shouldShowThinking(input: {
  sessionStatus?: SessionStatus | null
  timelineLength: number
  streaming: boolean
  initialSendPending?: boolean
  hasWaitStatus: boolean
  activeRoundIndex: number
  interruptedRounds: ReadonlySet<number>
}): boolean {
  const active =
    input.sessionStatus === 'running'
    || (input.sessionStatus === 'pending' && input.timelineLength > 0)
    || input.streaming
    || input.initialSendPending
    // U2: 等待人类输入/后台任务时也展示原因(关闭开关时该条件恒 false=现状)
    || (input.hasWaitStatus && input.sessionStatus === 'waiting')
  return active && !input.interruptedRounds.has(input.activeRoundIndex)
}

/**
 * 判断是否展示空对话占位
 *
 * Args:
 *   input: 时间线长度、流式状态与是否携带初始消息
 *
 * Returns:
 *   是否展示空状态
 */
export function shouldShowEmptyTimeline(input: {
  timelineLength: number
  streaming: boolean
  hasInitialMessage?: boolean
}): boolean {
  return input.timelineLength === 0 && !input.streaming && !input.hasInitialMessage
}

/**
 * 归一化会话所属项目 ID
 *
 * Args:
 *   projectId: 会话原始 project_id
 *
 * Returns:
 *   字符串项目 ID; 非字符串时为 null
 */
export function resolveSessionProjectId(projectId: unknown): string | null {
  return typeof projectId === 'string' ? projectId : null
}

/**
 * 解析对话输入区挂载的知识库 ID
 *
 * 详情接口值优先, 缺失时回落全局会话列表值, 均为空时返回空数组(全部启用库)。
 *
 * Args:
 *   sessionKbIds: 会话详情返回的挂载值
 *   globalKbIds: 全局会话列表中的挂载值
 *
 * Returns:
 *   知识库 ID 列表
 */
export function resolveConversationKbIds(
  sessionKbIds?: string[],
  globalKbIds?: string[],
): string[] {
  return sessionKbIds ?? globalKbIds ?? []
}

/**
 * 思考指示器: 任务运行中的状态占位( spinner + 细粒度活动文案 )
 *
 * ThoughtBlock 内部展示思考过程文本(可折叠,永驻),
 * 底部指示器展示 spinner + 当前活动(如"正在准备运行环境"/"正在执行 xxx"),
 * 无活动信息时回退 fallbackText(默认"正在思考中..."),与 ThoughtBlock 互补。
 */
export function ThinkingIndicator({ activity, fallbackText }: { activity?: string | null; fallbackText?: string }) {
  const { enabled: motionEnabled } = useMotion()
  const { t } = useI18n()
  return (
    <div
      className={cn(
        'self-start inline-flex max-w-full items-center gap-2 rounded-full border border-border/70 bg-muted/50 px-3 py-1.5 text-sm text-muted-foreground',
        motionEnabled && 'motion-breathe',
      )}
    >
      <Loader2 className="size-4 shrink-0 animate-spin text-primary" />
      <span className="truncate">{activity || fallbackText || t('chat.detail.thinking')}</span>
    </div>
  )
}

/** 每轮回复顶部: 智能体昵称(运行时配置) + 状态徽标 + 该轮执行总时长 */
function RoundHeader({ status, duration }: { status?: SessionStatus | null; duration?: string | null }) {
  const { app_nickname: agentName, app_logo: appLogo, app_logo_dark: appLogoDark } = useAppSettings()
  const { enabled: motionEnabled } = useMotion()
  const { t } = useI18n()
  const meta = status ? ROUND_STATUS_META[status] : null
  const StatusIcon = meta?.icon
  /** 未配置 LOGO 时的默认图标 */
  const defaultAvatar = (
    <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary">
      <Languages size={14} />
    </span>
  )
  /**
   * 头像: 深色 LOGO 通过 dark: 变体自动切换(跟随 .dark 类),
   * 未配置深色版本时沿用浅色 LOGO, 均未配置时回退默认图标。
   */
  const avatar = appLogoDark ? (
    <>
      {appLogo ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={appLogo}
          alt={agentName}
          className="size-6 shrink-0 rounded-full object-cover dark:hidden"
        />
      ) : (
        <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary dark:hidden">
          <Languages size={14} />
        </span>
      )}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={appLogoDark}
        alt={agentName}
        className="hidden size-6 shrink-0 rounded-full object-cover dark:block"
      />
    </>
  ) : appLogo ? (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={appLogo}
      alt={agentName}
      className="size-6 shrink-0 rounded-full object-cover"
    />
  ) : (
    defaultAvatar
  )
  return (
    <div className="flex items-center gap-2 h-7 text-foreground">
      {/* 后台已配置 LOGO 时展示 LOGO, 否则回退默认图标 */}
      {avatar}
      <span className="text-sm font-medium">{agentName}</span>
      {meta && StatusIcon && (
        <span
          key={meta.labelKey}
          className={cn(
            'inline-flex items-center gap-1 rounded-full border px-1.5 py-0.5 text-xs leading-none',
            meta.className,
            motionEnabled && 'motion-icon-swap',
          )}
        >
          <StatusIcon size={11} className={cn('shrink-0', meta.spinning && 'animate-spin')} />
          {t(meta.labelKey)}
        </span>
      )}
      {duration && (
        <span className="text-xs tabular-nums text-muted-foreground">{duration}</span>
      )}
    </div>
  )
}

type SessionTimelineProps = Readonly<{
  contentColumnCls: string
  scrollContainerRef: RefObject<HTMLDivElement | null>
  onChatScroll: () => void
  onScrollToBottom: () => void
  showScrollToBottom: boolean
  collaboration: GroupCollaboration | null
  timeline: TimelineItem[]
  timelineUnits: TimelineUnit[]
  streaming: boolean
  hasInitialMessage?: boolean
  sessionStatus?: SessionStatus | null
  initialSendPending?: boolean
  hasWaitStatus: boolean
  activeRoundIndex: number
  interruptedRounds: ReadonlySet<number>
  deliveryEvidence: DeliveryEvidence | null
  deliveryEvidencePointer: boolean
  onDeliveryJump: (kind: DeliveryItemKind, id: string) => void
  completionCheck: CompletionCheck | null
  readOnly?: boolean
  onCompletionJump: (jump: string) => void
  renderItem: (item: TimelineItem, index: number, executing?: boolean) => ReactNode
  renderThinking: (fallbackText?: string) => ReactNode
}>

/** 消息时间线滚动区: 时间线单元、交付凭据、完成核对、思考指示器与一键到底 */
function SessionTimeline({
  contentColumnCls,
  scrollContainerRef,
  onChatScroll,
  onScrollToBottom,
  showScrollToBottom,
  collaboration,
  timeline,
  timelineUnits,
  streaming,
  hasInitialMessage,
  sessionStatus,
  initialSendPending,
  hasWaitStatus,
  activeRoundIndex,
  interruptedRounds,
  deliveryEvidence,
  deliveryEvidencePointer,
  onDeliveryJump,
  completionCheck,
  readOnly,
  onCompletionJump,
  renderItem,
  renderThinking,
}: SessionTimelineProps) {
  const { enabled: motionEnabled } = useMotion()
  const { t } = useI18n()
  const showEmpty = shouldShowEmptyTimeline({
    timelineLength: timeline.length,
    streaming,
    hasInitialMessage,
  })
  const showThinking = shouldShowThinking({
    sessionStatus,
    timelineLength: timeline.length,
    streaming,
    initialSendPending,
    hasWaitStatus,
    activeRoundIndex,
    interruptedRounds,
  })
  return (
    <div className="relative flex-1 min-h-0">
      <div ref={scrollContainerRef} onScroll={onChatScroll} className="h-full overflow-y-auto">
        <div className={`flex flex-col w-full gap-3 pt-3 ${contentColumnCls}`}>
          {/* U8 群 Bot 协作面板: 触发原因 / 仍在等待 / 失败原因 */}
          {collaboration && <GroupCollaborationPanel collaboration={collaboration} />}
          {showEmpty && (
            <div className="flex flex-col items-center justify-center gap-2 py-12 text-center">
              <span className="flex size-10 items-center justify-center rounded-full bg-muted text-muted-foreground">
                <MessageSquare size={18} />
              </span>
              <p className="text-sm text-foreground">{t('chat.detail.empty')}</p>
              <p className="text-xs text-muted-foreground">{t('chat.detail.emptyHint')}</p>
            </div>
          )}
          {timelineUnits.map((unit) => {
            if (unit.kind === 'round-header') {
              // 每轮回复最上方: 昵称(运行时配置) + 状态徽标 + 该轮执行总时长
              return <RoundHeader key={unit.id} status={unit.status} duration={unit.duration} />
            }
            if (unit.kind === 'interrupted') {
              // 该轮被用户打断: 在轮次末尾标注, 不参与任何执行动效
              return (
                <div key={unit.id} className="flex items-center justify-center gap-2 py-0.5">
                  <span className="h-px w-6 bg-border" />
                  <span className="text-xs text-muted-foreground">
                    {t('chat.detail.interrupted')}
                  </span>
                  <span className="h-px w-6 bg-border" />
                </div>
              )
            }
            if (unit.kind === 'process-group') {
              // 多条回复的轮次: 只留最后一条总结, 其余内容收进总折叠条
              return (
                <ProcessGroup
                  key={unit.id}
                  replyCount={unit.replyCount}
                  stepCount={unit.stepCount}
                  defaultCollapsed={unit.collapsed}
                  executing={unit.executing}
                >
                  {unit.items.map(({ item, index }) => renderItem(item, index, unit.executing))}
                </ProcessGroup>
              )
            }
            return renderItem(unit.item, unit.index, unit.executing)
          })}

          {/* 助理层P0 交付摘要: 完成后的可核对事实, 默认折叠(开关关闭时恒不渲染) */}
          {deliveryEvidence && (
            <div className={motionEnabled ? 'motion-fade-up' : undefined}>
              <DeliveryEvidenceCard
                evidence={deliveryEvidence}
                pointer={deliveryEvidencePointer}
                onJumpItem={onDeliveryJump}
              />
            </div>
          )}

          {/* U3 完成核对条: 最终回答下方, 只提示不阻断(开关关闭时恒不渲染) */}
          {completionCheck && (
            <div className={motionEnabled ? 'motion-fade-up' : undefined}>
              <CompletionCheckBar
                blockers={completionCheck.blockers}
                onJump={readOnly ? undefined : onCompletionJump}
              />
            </div>
          )}

          {/* pending(running): 会话运行中展示思考指示器。
              pending覆盖刷新场景: 沙箱创建期间GET返回pending,心跳不落库已丢失,
              无指示器会让界面空白(会话2f92922e反馈),pending期间回退"正在准备运行环境"。
              但刚创建、尚未发送任何消息的会话(如新建 Bot 群聊)也是 pending,
              此时没有执行可等待, 不应展示"准备运行环境"(timeline 为空即无消息) */}
          {showThinking && renderThinking(
            sessionStatus === 'pending' ? t('chat.detail.preparingEnv') : undefined
          )}

          <div className="h-[140px]" />
        </div>
      </div>

      {/* 一键到底: 用户上滑查看历史时出现在对话区右下角 */}
      {showScrollToBottom && (
        <button
          type="button"
          onClick={onScrollToBottom}
          aria-label={t('chat.detail.scrollToBottom')}
          title={t('chat.detail.scrollToBottom')}
          className="absolute bottom-4 right-4 z-20 inline-flex size-9 cursor-pointer items-center justify-center rounded-full border bg-background/95 text-foreground shadow-md backdrop-blur transition-colors hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring md:right-6 motion-pop-in"
        >
          <ArrowDown className="size-4" />
        </button>
      )}
    </div>
  )
}

type SessionComposerProps = Readonly<{
  contentColumnCls: string
  sessionId: string
  readOnly?: boolean
  planSteps: PlanStep[]
  uiFeatures: UiFeatures
  dispatchVisible: boolean
  onQueueSend: (message: string) => Promise<void>
  projectId: string | null
  queuedSends: SendQueueItem[]
  onRemoveQueuedSend: (id: string) => void
  onEditQueuedSend: (id: string) => void
  onMoveQueuedSend: (from: number, to: number) => void
  chatInputRef: RefObject<ChatInputRef | null>
  onSend: (
    message: string,
    files: FileInfo[],
    localPrefs?: LocalScopePrefs,
    skillIds?: string[],
  ) => Promise<void>
  modelId: string | null
  onModelChange: (modelId: string | null) => void
  onConfigureModels: () => void
  scopePrefs?: LocalScopePrefs
  kbIds: string[]
  isRunning: boolean
  onStop: () => void
  sendMode: ChatSendMode
}>

/** 底部计划/输入区: 只读提示、并行派活、排队状态、本地队列与输入框 */
function SessionComposer({
  contentColumnCls,
  sessionId,
  readOnly,
  planSteps,
  uiFeatures,
  dispatchVisible,
  onQueueSend,
  projectId,
  queuedSends,
  onRemoveQueuedSend,
  onEditQueuedSend,
  onMoveQueuedSend,
  chatInputRef,
  onSend,
  modelId,
  onModelChange,
  onConfigureModels,
  scopePrefs,
  kbIds,
  isRunning,
  onStop,
  sendMode,
}: SessionComposerProps) {
  const { t } = useI18n()
  return (
    <div className={`flex-shrink-0 bg-background py-4 ${contentColumnCls}`}>
      <PlanPanel className="mb-2" steps={planSteps} />
      {/* S1: Worker并行子任务进度面板(无Worker会话时零渲染) */}
      <WorkerPanel className="mb-2" sessionId={sessionId} />
      {readOnly ? (
        <div className="flex items-center justify-center gap-2 rounded-lg border border-dashed border-border bg-muted/30 py-3 text-xs text-muted-foreground">
          <Lock size={13} className="shrink-0" />
          {t('chat.detail.readOnly')}
        </div>
      ) : (
        <>
          {/* 助理层P0: 确有执行中的轮次才给出派活选择(空闲/新会话零渲染) */}
          {uiFeatures.parallel_dispatch && (
            <ParallelDispatchBar
              active={dispatchVisible}
              queueEnabled={uiFeatures.queued_execution}
              onQueueSend={onQueueSend}
              projectId={projectId}
            />
          )}
          {/* P1-3: 同会话排队状态(开关关闭/无排队时零渲染) */}
          {uiFeatures.queued_execution && (
            <QueueStatusBar sessionId={sessionId} />
          )}
          {/* 本地待发送队列: 运行中排队的消息, 当前轮结束后按序发送 */}
          <QueuedSendList
            items={queuedSends}
            onRemove={onRemoveQueuedSend}
            onEdit={onEditQueuedSend}
            onMove={onMoveQueuedSend}
          />
          <ChatInput
            ref={chatInputRef}
            onSend={onSend}
            // 模型选择器固定在发送按钮左侧(开关关闭时不渲染, 发送不带 model_id)
            modelPicker={
              uiFeatures.model_chat_selector ? (
                <ModelPicker
                  value={modelId}
                  onChange={onModelChange}
                  onConfigure={onConfigureModels}
                />
              ) : undefined
            }
            sessionId={sessionId}
            // 本机作用域回填(会话已生效值/首条消息预选值)
            scopePrefs={scopePrefs}
            // 会话知识库挂载: 详情接口/全局SSE列表任一可用即回填(空=全部启用库)
            kbIds={kbIds}
            // running(执行中)与pending(准备中,沙箱初始化/任务创建阶段)均允许停止,
            // 任务创建期间(可能持续数十秒)停止按钮不可缺失(生产8ac99cab反馈)
            isRunning={isRunning}
            onStop={onStop}
            // 队列关闭时回车必被 SESSION_BUSY 拒绝; 仅当存在派活入口时才拦下并指路
            busyHintEnabled={uiFeatures.session_input_trigger && uiFeatures.parallel_dispatch}
            onBusyHint={() => toast.info(t('chat.detail.busyHint'))}
            sendMode={sendMode}
          />
        </>
      )}
    </div>
  )
}

export type SessionConversationProps = Readonly<{
  hasPreview: boolean
  scrollContainerRef: RefObject<HTMLDivElement | null>
  onChatScroll: () => void
  onScrollToBottom: () => void
  showScrollToBottom: boolean
  collaboration: GroupCollaboration | null
  timeline: TimelineItem[]
  timelineUnits: TimelineUnit[]
  streaming: boolean
  hasInitialMessage?: boolean
  sessionStatus?: SessionStatus | null
  initialSendPending?: boolean
  hasWaitStatus: boolean
  activeRoundIndex: number
  interruptedRounds: ReadonlySet<number>
  deliveryEvidence: DeliveryEvidence | null
  deliveryEvidencePointer: boolean
  onDeliveryJump: (kind: DeliveryItemKind, id: string) => void
  completionCheck: CompletionCheck | null
  readOnly?: boolean
  onCompletionJump: (jump: string) => void
  renderItem: (item: TimelineItem, index: number, executing?: boolean) => ReactNode
  renderThinking: (fallbackText?: string) => ReactNode
  sessionId: string
  planSteps: PlanStep[]
  uiFeatures: UiFeatures
  dispatchVisible: boolean
  onQueueSend: (message: string) => Promise<void>
  projectId: string | null
  queuedSends: SendQueueItem[]
  onRemoveQueuedSend: (id: string) => void
  onEditQueuedSend: (id: string) => void
  onMoveQueuedSend: (from: number, to: number) => void
  chatInputRef: RefObject<ChatInputRef | null>
  onSend: (
    message: string,
    files: FileInfo[],
    localPrefs?: LocalScopePrefs,
    skillIds?: string[],
  ) => Promise<void>
  modelId: string | null
  onModelChange: (modelId: string | null) => void
  onConfigureModels: () => void
  scopePrefs?: LocalScopePrefs
  kbIds: string[]
  isRunning: boolean
  onStop: () => void
  sendMode: ChatSendMode
}>

/**
 * 会话详情对话主区
 *
 * 主列由消息时间线滚动区与底部输入区组成; 预览面板/VNC 弹窗由父级负责。
 *
 * Args:
 *   props: 时间线数据、展示态判据与输入区回调
 *
 * Returns:
 *   对话主列 JSX
 */
export function SessionConversation(props: SessionConversationProps) {
  // 对话列宽规则(单一来源): 预览面板展开时占满整列,否则居中768px
  const contentColumnCls = `mx-auto w-full px-4 ${props.hasPreview ? '' : 'max-w-[768px]'}`
  return (
    // 滚动容器占满整列宽度, 滚动条贴到页面最右侧;
    // 内容仍保持居中 768px 列, 用内层 padding 维持原视觉
    <div className="flex flex-col flex-1 min-h-0 w-full min-w-0">
      <SessionTimeline
        contentColumnCls={contentColumnCls}
        scrollContainerRef={props.scrollContainerRef}
        onChatScroll={props.onChatScroll}
        onScrollToBottom={props.onScrollToBottom}
        showScrollToBottom={props.showScrollToBottom}
        collaboration={props.collaboration}
        timeline={props.timeline}
        timelineUnits={props.timelineUnits}
        streaming={props.streaming}
        hasInitialMessage={props.hasInitialMessage}
        sessionStatus={props.sessionStatus}
        initialSendPending={props.initialSendPending}
        hasWaitStatus={props.hasWaitStatus}
        activeRoundIndex={props.activeRoundIndex}
        interruptedRounds={props.interruptedRounds}
        deliveryEvidence={props.deliveryEvidence}
        deliveryEvidencePointer={props.deliveryEvidencePointer}
        onDeliveryJump={props.onDeliveryJump}
        completionCheck={props.completionCheck}
        readOnly={props.readOnly}
        onCompletionJump={props.onCompletionJump}
        renderItem={props.renderItem}
        renderThinking={props.renderThinking}
      />
      <SessionComposer
        contentColumnCls={contentColumnCls}
        sessionId={props.sessionId}
        readOnly={props.readOnly}
        planSteps={props.planSteps}
        uiFeatures={props.uiFeatures}
        dispatchVisible={props.dispatchVisible}
        onQueueSend={props.onQueueSend}
        projectId={props.projectId}
        queuedSends={props.queuedSends}
        onRemoveQueuedSend={props.onRemoveQueuedSend}
        onEditQueuedSend={props.onEditQueuedSend}
        onMoveQueuedSend={props.onMoveQueuedSend}
        chatInputRef={props.chatInputRef}
        onSend={props.onSend}
        modelId={props.modelId}
        onModelChange={props.onModelChange}
        onConfigureModels={props.onConfigureModels}
        scopePrefs={props.scopePrefs}
        kbIds={props.kbIds}
        isRunning={props.isRunning}
        onStop={props.onStop}
        sendMode={props.sendMode}
      />
    </div>
  )
}
