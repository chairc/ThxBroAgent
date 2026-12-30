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

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { SessionHeader } from '@/components/sessions/session-header'
import type { ChatInputRef } from '@/components/chat/chat-input'
import { backfillScope, persistScopePrefs, type LocalScopePrefs } from '@/lib/local/local-scope'
import { ChatMessage } from '@/components/chat/chat-message'
import { buildGroupCollaboration } from '@/lib/chat/group-collaboration'
import { botGroupApi, type BotGroupMember } from '@/lib/api/bots'
import { deriveDeliveryEvidence, type DeliveryItemKind } from '@/lib/session/delivery-evidence'
import { latestCompletionCheck } from '@/lib/session/completion-check'
import { WaitStatusBar } from '@/components/chat/wait-status-bar'
import { resolveWaitStatus } from '@/lib/session/wait-status'
import { deriveDispatchVisibility, shouldInterruptBeforeSend } from '@/lib/session/session-dispatch-state'
import { useIsMobile } from '@/hooks/use-mobile'
import { useSessionDetail } from '@/hooks/use-session-detail'
import { SessionDetailFallback } from '@/components/chat/session-detail-fallback'
import { SessionDetailOverlays, SessionPreviewPanels } from '@/components/chat/session-detail-overlays'
import {
  isSessionActiveStatus,
  isSessionAdvancingStatus,
  isSessionRunningStatus,
  resolveActiveRoundIndex,
  resolveSessionDisplayTitle,
  shouldAutoFollowSession,
} from '@/components/chat/session-detail-state'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { useChatFlowPrefs } from '@/hooks/use-chat-flow-prefs'
import { useChatModelSelection } from '@/hooks/use-chat-model-selection'
import { useSessionSendQueue } from '@/hooks/use-session-send-queue'
import { useSessions } from '@/hooks/use-sessions'
import { getToolKind } from '@/components/chat/tool-use/utils'
import {
  SessionConversation,
  ThinkingIndicator,
  buildTimelineUnits,
  findLatestTool,
  resolveConversationKbIds,
  resolveSessionProjectId,
  type RoundHeaderInfo,
} from '@/components/chat/session-conversation'
import {
  eventsToTimeline,
  getLatestPlanFromEvents,
  buildLocalUserMessageEvent,
  getLatestActivityText,
  formatDuration,
  eventTsToMs,
} from '@/lib/session/session-events'
import type { ToolEvent, FileInfo, SessionStatus } from '@/lib/api/types'
import { configApi, sessionApi } from '@/lib/api'
import type { AttachmentFile, TimelineItem } from '@/lib/session/session-events'
import { toast } from 'sonner'
import { useAuth } from '@/providers/auth-provider'
import { useAssetPermission } from '@/hooks/use-asset-permission'
import { useMotion } from '@/providers/motion-provider'
import { useI18n } from '@/i18n/provider'
import { cn } from '@/lib/utils'

export type SessionDetailViewProps = Readonly<{
  sessionId: string
  initialMessage?: string
  initialAttachments?: string[]
  /** 发起前确认的本机作用域(Y2: 首页选择随首条消息提交并回填会话记忆) */
  initialLocalPrefs?: LocalScopePrefs
  /** 首页选择的技能ID(随首条消息提交, 仅本轮上下文) */
  initialSkillIds?: string[]
  hasInitialMessage?: boolean
  /** 只读模式(超管查看他人会话): 禁发消息/禁停任务/禁空流,仅回放已有事件 */
  readOnly?: boolean
}>

/** 距底部小于该像素值视为"停留在底部": 流式回答自动跟随滚动 */
const AUTO_FOLLOW_THRESHOLD_PX = 24
/** 距底部大于该像素值时显示"一键到底"按钮 */
const SCROLL_BUTTON_THRESHOLD_PX = 80
/** 空群成员快照: 引用稳定, 供开关关闭时直接派生 */
const EMPTY_GROUP_MEMBERS: BotGroupMember[] = []

export function SessionDetailView({ sessionId, initialMessage, initialAttachments, initialLocalPrefs, initialSkillIds, hasInitialMessage, readOnly }: SessionDetailViewProps) {
  const router = useRouter()
  // 移动端(<768px)文件预览改用全屏弹窗: 侧栏固定最小宽度360px会溢出手机屏宽,
  // 导致关闭按钮被挤出视口、内容无法横向拖动查看
  const isMobile = useIsMobile()
  // 动效总开关: 关闭时滚动直接到位, 且不追加任何入场类
  const { enabled: motionEnabled } = useMotion()
  const { t } = useI18n()
  // 重新登录: 清本地登录态后由 AuthGuard 放行到 /login(仅跳转不清态会被弹回首页)
  const { logout } = useAuth()
  // 对话内技能使用与技能提炼均需技能读写权限
  const { canRead: canReadSkills, canWrite: canWriteSkills } = useAssetPermission(
    'asset.skill.read',
    'asset.skill.write',
  )
  const canUseSkills = canReadSkills && canWriteSkills
  // 全局会话列表(由SessionsProvider通过SSE实时推送), 用于跨浏览器/跨标签页同步:
  // 当其他浏览器在本会话发送新消息时, 全局状态会从completed→running,
  // 据此触发本地启动空流接收新事件, 避免需要手动刷新才能看到新内容。
  // 只读模式不启用: 他人会话不在本用户全局列表中,且空流(chat写接口)会被归属校验拒绝。
  const { sessions: globalSessions, renameSession } = useSessions()
  const globalSession = globalSessions.find((s) => s.session_id === sessionId)
  const globalStatus = readOnly ? undefined : globalSession?.status
  const {
    session,
    files,
    events,
    loading,
    error,
    refresh,
    refreshFiles,
    sendMessage,
    stopSession,
    streaming,
  } = useSessionDetail(sessionId, readOnly || hasInitialMessage, globalStatus)

  const timeline = useMemo(() => eventsToTimeline(events), [events])
  // U1: 功能开关(工具失败内联卡等纯前端展示; 拉取失败回落全 false=现状)
  const uiFeatures = useUiFeatures()
  // U11: 会话级模型选择(按 session_id 记忆; 选择器关闭时该值不会随请求发送)
  const { modelId, setModelId } = useChatModelSelection(sessionId)
  // 对话流本机偏好(右侧面板自动展开 / 运行中发送方式 / 工具明细展示)
  const [chatFlowPrefs] = useChatFlowPrefs()
  // U8: 群 Bot 协作可见（开关关闭时不请求群成员、不渲染面板）
  const groupMode = typeof session?.bot_mode === 'string' ? session.bot_mode : ''
  const groupCollabVisible = uiFeatures.group_collab_visibility && groupMode === 'group'
  const [fetchedGroupMembers, setFetchedGroupMembers] = useState<BotGroupMember[]>([])
  // 开关关闭或非群会话时不展示成员: 渲染期派生, 不在 effect 里清空
  const groupMembers = groupCollabVisible ? fetchedGroupMembers : EMPTY_GROUP_MEMBERS
  useEffect(() => {
    if (!groupCollabVisible) return
    let alive = true
    botGroupApi
      .getGroup(sessionId)
      .then((group) => {
        if (alive) setFetchedGroupMembers(group.members)
      })
      .catch(() => {
        if (alive) setFetchedGroupMembers([])
      })
    return () => {
      alive = false
    }
  }, [groupCollabVisible, sessionId])
  // pending/running/waiting 都算"本轮还没结束", 只有 completed 才算收尾
  const groupTurnActive = isSessionAdvancingStatus(session?.status)
  const collaboration = useMemo(
    () =>
      uiFeatures.group_collab_visibility && groupMode === 'group' && groupMembers.length > 0
        ? buildGroupCollaboration(events, groupMembers, groupTurnActive)
        : null,
    [uiFeatures.group_collab_visibility, groupMode, groupMembers, events, groupTurnActive],
  )
  const planSteps = useMemo(() => getLatestPlanFromEvents(events), [events])
  // 当前活动状态文案(心跳软警告/最近工具),供思考指示器展示细粒度进度
  const activityText = useMemo(() => getLatestActivityText(events), [events])
  const [nowMs, setNowMs] = useState(() => Date.now())
  // U2 等待原因可见化: 关时返回 null(渲染原思考指示器), 开时由既有事件流派生阶段/动作/时长
  const waitStatus = useMemo(
    () =>
      resolveWaitStatus({
        enabled: uiFeatures.wait_reason,
        events,
        sessionStatus: session?.status,
        nowMs,
      }),
    [uiFeatures.wait_reason, events, session?.status, nowMs],
  )
  // 思考/等待指示器: U2 开启时渲染三段式状态条(含停止入口), 关闭时维持现状
  const renderThinking = (fallbackText?: string) =>
    waitStatus ? (
      <div className={motionEnabled ? 'motion-fade-up' : undefined}>
        <WaitStatusBar
          status={waitStatus}
          fallbackText={fallbackText}
          onStop={readOnly ? undefined : () => void stopSession()}
        />
      </div>
    ) : (
      <ThinkingIndicator activity={activityText} fallbackText={fallbackText} />
    )
  // U3 完成核对(warn): 关闭开关时不解析不渲染(与现状一致); 只提示, 不参与任何阻断
  const completionCheck = useMemo(
    () => (uiFeatures.completion_gate ? latestCompletionCheck(events) : null),
    [uiFeatures.completion_gate, events],
  )
  // 助理层P0 交付凭据: 仅任务完成后从既有事件派生, 开关关闭时不计算不渲染
  const deliveryEvidence = useMemo(
    () => (uiFeatures.delivery_evidence && session?.status === 'completed'
      ? deriveDeliveryEvidence(events)
      : null),
    [uiFeatures.delivery_evidence, session?.status, events],
  )
  // 初始消息乐观时间线: 详情加载完成前(loading分支)即时渲染用户消息,
  // 消除"跳转→等待GET→才显示我的消息"的空白窗口
  const initialTimeline = useMemo(
    () =>
      hasInitialMessage && initialMessage
        ? eventsToTimeline([buildLocalUserMessageEvent(initialMessage)])
        : [],
    [hasInitialMessage, initialMessage]
  )

  // 会话活跃状态: running(执行中) 或 waiting(等待用户输入)
  // VNC按钮、内嵌VNC、工具预览面板的VNC入口均依赖此状态
  // waiting状态下用户可能需要手动操作浏览器(如选择登录方式),VNC必须可用
  const isSessionActive = isSessionActiveStatus(session?.status)
  // 整轮执行已结束: 思考/执行过程统一折叠, 对话区只保留最终输出
  const processCompleted = session?.status === 'completed'
  // 沙箱是否仍存在(TTL内未销毁): 会话结束后沙箱仍保留,用户可通过VNC查看操作结果
  const hasSandbox = !!session?.sandbox_id

  // 标题兜底(无需刷新页面): 详情标题仍是创建占位时,用全局会话列表(SSE实时推送)
  // 的标题补位。覆盖 title 事件丢失场景(消费端挂载前已产出、跨标签页、旧连接等),
  // 避免当前对话标题停留在"新对话"直到手动刷新。
  const displayTitle = resolveSessionDisplayTitle(session?.title, globalSession?.title)

  // 会话作用域回填(W2一致性): localStorage丢失(换设备/清缓存/桌面重装)时,
  // 用后端Redis持久化的最近生效作用域回填会话键(仅本地缺失时写, 本地选择优先),
  // 防止后续轮次静默扩大到全部授权目录
  useEffect(() => {
    if (!session) return
    backfillScope(sessionId, {
      local_approval_mode: session.local_approval_mode,
      local_workspace_dirs: session.local_workspace_dirs,
    })
  }, [session, sessionId])

  // 作用域下拉回填: 会话已生效值优先, 首次发消息前回退首条消息预选值
  const scopePrefs = useMemo<LocalScopePrefs | undefined>(() => {
    const hasSessionScope = Boolean(
      session?.local_approval_mode || session?.local_workspace_dirs?.length
    )
    if (!hasSessionScope) return initialLocalPrefs
    return {
      local_approval_mode: session?.local_approval_mode ?? undefined,
      local_workspace_dirs: session?.local_workspace_dirs ?? undefined,
    }
  }, [session?.local_approval_mode, session?.local_workspace_dirs, initialLocalPrefs])

  // 运行中/等待中会话: 找到最后一个 thought 项索引,标记为活跃(展开显示当前思考)。
  // 用户切换到运行中会话时,直接看到"正在思考中"上面的当前思考内容;
  // 已完成会话返回 -1,所有 thought 项折叠(用户可手动展开)。
  const activeThoughtIndex = useMemo(() => {
    if (session?.status !== 'running' && session?.status !== 'waiting') return -1
    for (let i = timeline.length - 1; i >= 0; i--) {
      if (timeline[i].kind === 'thought') return i
    }
    return -1
  }, [timeline, session?.status])

  // 反问卡片可交互范围: 仅会话处于 waiting、指向最后一个提问, 且其后没有
  // 新的用户消息(已作答)。历史提问与其他轮次只展示内容, 避免误触重复回答。
  const lastAskItemId = useMemo(() => {
    if (session?.status !== 'waiting') return null
    for (let i = timeline.length - 1; i >= 0; i--) {
      const item = timeline[i]
      if (item.kind === 'user') return null
      if (item.kind === 'assistant' && item.data.is_ask === true) return item.id
    }
    return null
  }, [timeline, session?.status])

  // 会话是否仍在推进: 决定最后一轮的耗时长是否持续计时
  const sessionActive = isSessionAdvancingStatus(session?.status)

  // 计时节拍: 推进期间每秒刷新nowMs驱动进行中轮次的耗时标题走动
  // (useMemo内禁止调用Date.now等非纯函数,由外部时钟状态注入);
  // 停止推进后卸载定时器——历史轮次耗时已按事件时间冻结,无需刷新
  useEffect(() => {
    // streaming 期间(收尾瞬间会话状态已不是 running)仍需走动, 保证等待状态条时长不冻结
    if (!sessionActive && !streaming) return
    const timer = setInterval(() => setNowMs(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [sessionActive, streaming])

  /**
   * 每轮问答耗时(秒), 与时间线轮次同序(第 N 项=时间线第 N 轮)。
   *
   * - 起点: 该轮用户消息事件的 created_at
   * - 终点: 该轮所有事件中最晚的 created_at(历史轮次, 冻结不变)
   * - 进行中的最后一轮: 终点取当前时间, 持续计时; 换轮后即冻结, 不会回退
   *
   * 轮次按 role=user 的消息事件切分, 与时间线中 user 项一一对应。
   */
  const roundDurations = useMemo<Array<number | null>>(() => {
    const rounds: Array<{ start: number | null; end: number | null }> = []
    for (const ev of events) {
      const ts = eventTsToMs((ev.data as { created_at?: unknown } | undefined)?.created_at)
      if (ev.type === 'message' && (ev.data as { role?: string }).role === 'user') {
        rounds.push({ start: ts, end: ts })
        continue
      }
      if (rounds.length === 0 || ts === null) continue
      const current = rounds[rounds.length - 1]
      // 轮次终点取该轮所有事件(思考/步骤/工具/答复)中最晚的时刻
      if (current.end === null || ts > current.end) current.end = ts
    }
    return rounds.map((round, index) => {
      if (round.start === null) return null
      const isLastRound = index === rounds.length - 1
      const end = isLastRound && sessionActive ? nowMs : round.end
      if (end === null || end < round.start) return null
      return Math.max(0, Math.floor((end - round.start) / 1000))
    })
  }, [events, sessionActive, nowMs])

  /**
   * 折叠标题亮光动效仅在执行中显示:
   * 仅会话推进中(running/pending)的最后一轮标记为执行中, 其余轮次/完成态不显示动效。
   */
  const activeRoundIndex = resolveActiveRoundIndex(session?.status, roundDurations.length)

  const sessionStatus = session?.status ?? null
  /**
   * 每轮回复顶部标题: 进行中的最后一轮用会话状态(执行中/等待输入/准备中),
   * 历史轮次为"已完成"; 状态与耗时分离展示(徽标 + 时长)。
   */
  const roundHeaders = useMemo<Array<RoundHeaderInfo | null>>(() => {
    return roundDurations.map((seconds, index) => {
      if (seconds === null) return null
      const isLastRound = index === roundDurations.length - 1
      const status: SessionStatus =
        isLastRound && sessionActive && sessionStatus ? sessionStatus : 'completed'
      return { status, duration: formatDuration(seconds) }
    })
  }, [roundDurations, sessionActive, sessionStatus])

  // 被打断的轮次索引: 用户停止或「立即发送」打断时记录,
  // 用于在该轮末尾标注「该对话已打断」并关闭该轮的执行动效
  const [interruptedRounds, setInterruptedRounds] = useState<ReadonlySet<number>>(() => new Set())
  const markRoundInterrupted = useCallback(() => {
    if (activeRoundIndex < 0) return
    setInterruptedRounds((prev) => {
      if (prev.has(activeRoundIndex)) return prev
      const next = new Set(prev)
      next.add(activeRoundIndex)
      return next
    })
  }, [activeRoundIndex])
  /** 停止失败时回滚标记: 会话仍在执行, 不应显示「已打断」 */
  const clearRoundInterrupted = useCallback(() => {
    setInterruptedRounds((prev) => {
      if (!prev.has(activeRoundIndex)) return prev
      const next = new Set(prev)
      next.delete(activeRoundIndex)
      return next
    })
  }, [activeRoundIndex])

  // 多轮回复编排: 每轮顶部为"昵称(运行时配置)+状态+执行时长"标题, 只保留最后一条总结,
  // 其余内容聚合为一个"执行过程"总折叠条
  const timelineUnits = useMemo(
    () =>
      buildTimelineUnits(
        timeline,
        processCompleted,
        roundHeaders,
        activeRoundIndex,
        interruptedRounds,
      ),
    [timeline, processCompleted, roundHeaders, activeRoundIndex, interruptedRounds]
  )

  const [fileListOpen, setFileListOpen] = useState(false)
  const [previewFile, setPreviewFile] = useState<AttachmentFile | null>(null)
  const [previewTool, setPreviewTool] = useState<ToolEvent | null>(null)
  const [vncOpen, setVncOpen] = useState(false)
  // 从回答提炼技能: 仅用户主动点击后生成草稿, 确认后才保存
  const [extractMessageId, setExtractMessageId] = useState<string | null>(null)
  // 技能提炼模式(管理端-通用配置): off时不展示任何提炼入口, manual/auto展示手动入口;
  // 无技能读写权限时不展示入口也不请求配置
  const [skillExtractionMode, setSkillExtractionMode] = useState<'off' | 'auto' | 'manual'>('auto')
  useEffect(() => {
    if (!canUseSkills) return
    let cancelled = false
    configApi
      .getAgentConfig()
      .then((data) => {
        if (cancelled) return
        const mode = data?.skill_extraction_mode
        if (mode === 'off' || mode === 'manual' || mode === 'auto') setSkillExtractionMode(mode)
      })
      .catch(() => {
        // 配置读取失败时保持默认(不拦截用户手动提炼)
      })
    return () => {
      cancelled = true
    }
  }, [canUseSkills])
  // 预览来源: 'auto'=自动追踪(会话运行中跟随最新工具), 'user'=用户手动点击历史工具
  // VNC粘性模式: auto时VNC持续显示(不随工具状态切换断开), user时显示截图
  const [previewSource, setPreviewSource] = useState<'auto' | 'user'>('auto')
  const initialMessageSentRef = useRef(false)
  // 初始消息重试控制: 发送失败(SSE错误/网络异常)时自动重试,最多3次
  // 避免因偶发错误导致会话永久空置(无消息→被列表过滤→用户感知"创建失败")
  const initialMessageRetryRef = useRef(0)
  const MAX_INITIAL_MESSAGE_RETRIES = 3
  // 记录已处理的error引用,避免同一错误重复触发重试
  const lastHandledErrorRef = useRef<Error | null>(null)
  const scrollContainerRef = useRef<HTMLDivElement>(null)
  const prevToolCountRef = useRef<number>(0)
  // 会话切换后首次加载完成标记(配合 key 重挂载,每次切换重置)
  const hasInitialScrolledRef = useRef(false)
  // 用户已主动向上滚动(离开底部): 流式回答不再自动跟随, 尊重当前阅读位置
  const userLeftBottomRef = useRef(false)
  // 是否显示右下角"一键到底"按钮(距底部较远时才出现)
  const [showScrollToBottom, setShowScrollToBottom] = useState(false)

  /** 回到底部(手动触发): 平滑滚到底并隐藏按钮 */
  const handleScrollToBottom = useCallback(() => {
    const container = scrollContainerRef.current
    if (!container) return
    userLeftBottomRef.current = false
    container.scrollTo({ top: container.scrollHeight, behavior: motionEnabled ? 'smooth' : 'auto' })
    setShowScrollToBottom(false)
  }, [motionEnabled])

  /** 监听对话区滚动: 记录是否停留在底部, 并控制"一键到底"按钮显隐 */
  const handleChatScroll = useCallback(() => {
    const container = scrollContainerRef.current
    if (!container) return
    const distance = container.scrollHeight - container.scrollTop - container.clientHeight
    // 只有明确上滑离开底部(超过容差)才停止自动跟随
    userLeftBottomRef.current = distance > AUTO_FOLLOW_THRESHOLD_PX
    setShowScrollToBottom(distance > SCROLL_BUTTON_THRESHOLD_PX)
  }, [])

  const hasPreview = previewFile !== null || previewTool !== null

  // 初始消息发送待启动(派生只读值,替代渲染期读取ref——ref读取仅限effect内):
  // 建会话页在发送effect尚未执行的时间窗口展示思考指示器;
  // sendMessage一执行即追加本地乐观回显(timeline非空),条件自动收敛为false
  const initialSendPending = hasInitialMessage && !loading && timeline.length === 0

  /**
   * 派活冲突: 仅"确有执行中的轮次"成立, 决定是否出现"排到之后/新建会话"入口。
   *
   * 判据收敛为纯函数 deriveDispatchVisibility: 只看会话状态与是否已有真实轮次。
   * 不再使用 streaming(任务结束后可能滞留, 会让提示条常驻),
   * waiting(等待人类输入)同样不构成冲突。
   */
  const dispatchVisibility = deriveDispatchVisibility({
    status: session?.status ?? null,
    timelineHasRound: timeline.length > 0,
    readOnly: Boolean(readOnly),
  })

  /**
   * 将 previewTool 解析为 timeline 中最新版本的工具对象。
   * 自动跟踪设置 previewTool 时工具事件可能尚无 content（如截图），
   * 后续 SSE 更新后 timeline 中对象已刷新但 state 仍为旧引用。
   * 通过 tool_call_id 匹配获取最新版本。
   */
  const resolvedPreviewTool = useMemo(() => {
    if (!previewTool) return null
    const id = (previewTool as { tool_call_id?: string }).tool_call_id
    if (!id) return previewTool

    for (let i = timeline.length - 1; i >= 0; i--) {
      const item = timeline[i]
      if (item.kind === 'tool' && (item.data as { tool_call_id?: string }).tool_call_id === id) {
        return item.data
      }
      if (item.kind === 'step') {
        for (const t of item.tools) {
          if ((t as { tool_call_id?: string }).tool_call_id === id) return t
        }
      }
    }
    return previewTool
  }, [previewTool, timeline])

  // 任务运行中自动追踪最新工具预览（VNC 打开时暂停）
  // 「显示文件修改过程」关闭时不再自动展开右侧面板: 计数也不更新,
  // 重新开启后 effect 重跑即可立刻追上当前最新工具(见 spec 验收 A3)
  useEffect(() => {
    if (!chatFlowPrefs.autoOpenMachinePanel) return
    if (session?.status !== 'running' || vncOpen) return

    const latestTool = findLatestTool(timeline)
    const toolCount = timeline.reduce((n, item) => {
      if (item.kind === 'tool') return n + 1
      if (item.kind === 'step') return n + item.tools.length
      return n
    }, 0)

    if (toolCount > prevToolCountRef.current && latestTool) {
      setPreviewTool(latestTool)
      setPreviewFile(null)
      setPreviewSource('auto')
      // 滚动行为由下方内容高度监听统一处理: 停留在底部时自动跟随, 上滑查看历史时不动
    }
    prevToolCountRef.current = toolCount
  }, [timeline, session?.status, vncOpen, chatFlowPrefs.autoOpenMachinePanel])

  // 会话切换后首次加载完成: 统一滚动到底部展示最新内容。
  // 任务列表点进已完成的历史任务时, 也应直接落在最后一轮对话, 而非停在第一条提问。
  // 配合 page.tsx 的 key={sessionId} 重挂载机制,每次会话切换 ref 重置 → 重新触发。
  // 依赖 timeline.length 确保 events 已加载(避免空 timeline 滚动无意义)。
  // 用 ResizeObserver 监听内容高度变化,等异步渲染(MarkdownContent/图片)稳定后再滚动,
  // 比固定 setTimeout 延迟更健壮(适应不同会话大小和渲染速度)。
  useEffect(() => {
    if (hasInitialScrolledRef.current || loading || !session) return

    // 等 timeline 有内容再滚动(确保历史事件已渲染)
    if (timeline.length === 0) return

    hasInitialScrolledRef.current = true

    const container = scrollContainerRef.current
    if (!container) return

    // 内容可能异步渲染(MarkdownContent/图片等),用 ResizeObserver 监听内容高度变化。
    // 高度稳定 150ms 后滚动到底部,确保所有内容渲染完成。
    let stableTimer: ReturnType<typeof setTimeout> | null = null
    const scrollToBottom = () => {
      container.scrollTo({ top: container.scrollHeight, behavior: 'auto' })
    }

    // 监听滚动容器的第一个子元素(内容容器)的高度变化
    const contentEl = container.firstElementChild as HTMLElement | null
    const ro = new ResizeObserver(() => {
      // 用户已手动上滑查看历史: 放弃自动到底, 尊重当前阅读位置
      if (userLeftBottomRef.current) return
      if (stableTimer) clearTimeout(stableTimer)
      stableTimer = setTimeout(scrollToBottom, 150)
    })
    if (contentEl) ro.observe(contentEl)

    // 初始立即滚动一次(应对快速渲染场景)
    scrollToBottom()

    // 3秒后停止监听(初始加载内容应已稳定,避免长期占用)
    const stopTimer = setTimeout(() => {
      ro.disconnect()
      if (stableTimer) clearTimeout(stableTimer)
    }, 3000)

    return () => {
      ro.disconnect()
      if (stableTimer) clearTimeout(stableTimer)
      clearTimeout(stopTimer)
    }
  }, [loading, session, timeline.length])

  // 内容高度变化(流式增量/图片与Markdown异步渲染)不会触发 scroll 事件,
  // 这里统一处理跟随滚动与"一键到底"按钮显隐:
  // - 会话推进中且用户停留在底部: 自动滚到最下面, 持续跟随最新回答
  // - 用户正在查看历史(已上滑离开底部): 保持阅读位置, 不自动滚动
  const autoFollow = shouldAutoFollowSession(streaming, session?.status)
  useEffect(() => {
    const container = scrollContainerRef.current
    if (!container) return
    const contentEl = container.firstElementChild as HTMLElement | null
    if (!contentEl) return
    const ro = new ResizeObserver(() => {
      if (autoFollow && !userLeftBottomRef.current) {
        container.scrollTop = container.scrollHeight
        setShowScrollToBottom(false)
        return
      }
      const distance = container.scrollHeight - container.scrollTop - container.clientHeight
      setShowScrollToBottom(distance > SCROLL_BUTTON_THRESHOLD_PX)
    })
    ro.observe(contentEl)
    return () => ro.disconnect()
  }, [autoFollow, loading, session?.session_id])

  // 初始消息发送失败(error状态变更)时重置标记,允许自动重试
  // 必须在发送useEffect之前定义,确保React同一commit内先重置ref再触发重试
  // lastHandledErrorRef避免同一error引用重复触发(成功重试后streaming变false也不会误触发)
  useEffect(() => {
    if (
      error &&
      error !== lastHandledErrorRef.current &&
      hasInitialMessage &&
      initialMessageSentRef.current &&
      !streaming &&
      initialMessageRetryRef.current < MAX_INITIAL_MESSAGE_RETRIES
    ) {
      initialMessageRetryRef.current += 1
      lastHandledErrorRef.current = error
      initialMessageSentRef.current = false
      console.warn(
        `Initial message send failed, retrying (attempt ${initialMessageRetryRef.current}/${MAX_INITIAL_MESSAGE_RETRIES}): ${error.message}`
      )
    }
  }, [error, hasInitialMessage, streaming])

  useEffect(() => {
    if (
      initialMessage &&
      !initialMessageSentRef.current &&
      session &&
      !loading &&
      !streaming
    ) {
      initialMessageSentRef.current = true
      // Y2: 发起前确认的本机作用域随首条消息提交, 并回填会话记忆
      // (ChatInput挂载已读会话键, 此处写入使后续轮次/刷新后UI一致)
      if (initialLocalPrefs) {
        persistScopePrefs(sessionId, initialLocalPrefs)
      }
      sendMessage(
        initialMessage,
        initialAttachments || [],
        initialLocalPrefs,
        canUseSkills ? initialSkillIds : undefined,
      )
        .then(() => {
          // 发送成功: 重置重试计数器(后续手动发送不受影响)
          initialMessageRetryRef.current = 0
          lastHandledErrorRef.current = null
          setTimeout(() => {
            router.replace(`/sessions/${sessionId}`)
          }, 100)
        })
        .catch((e) => {
          toast.error(e instanceof Error ? e.message : t('chat.detail.sendFailed'))
          // 同步异常(罕见): 重置标记允许下次effect触发重试
          initialMessageSentRef.current = false
        })
    }
  }, [initialMessage, initialAttachments, initialLocalPrefs, initialSkillIds, canUseSkills, session, loading, streaming, sendMessage, sessionId, router, t])

  /** 运行中发送的打断判据: 与停止按钮同口径(running/pending 均视为本轮未结束) */
  const sessionBusy = isSessionRunningStatus(session?.status)
  const interruptBeforeSend = shouldInterruptBeforeSend({
    status: session?.status,
    sendMode: chatFlowPrefs.sendMode,
  })
  // 本地发送队列: 排队模式下运行中的消息只入队, 当前轮结束后按序逐条发送
  const { items: queuedSends, enqueue: enqueueSend, remove: removeQueuedSend, move: moveQueuedSend, take: takeQueuedSend } = useSessionSendQueue({
    sessionId,
    busy: sessionBusy,
    sendMessage,
  })
  // 重新编辑排队消息时回填输入框
  const chatInputRef = useRef<ChatInputRef>(null)

  const handleEditQueuedSend = useCallback(
    (id: string) => {
      const item = takeQueuedSend(id)
      if (!item) return
      // 附件不回填(只回填文本), 需要时由用户重新上传
      chatInputRef.current?.setInputText(item.text)
    },
    [takeQueuedSend]
  )

  const handleSend = useCallback(
    async (message: string, uploadedFiles: FileInfo[], localPrefs?: LocalScopePrefs, skillIds?: string[]) => {
      // U11: 开关关闭时不携带 model_id(与改造前一致), 由后端默认模型解析
      const selectedModelId = uiFeatures.model_chat_selector ? (modelId ?? undefined) : undefined
      // 无技能读写权限时不携带技能引用(含排队回放场景)
      const allowedSkillIds = canUseSkills ? skillIds : undefined
      try {
        const attachmentIds = uploadedFiles.map((f) => f.id)
        // 「排队」: 运行中只入本地队列(输入框上方列表), 等当前轮结束再按顺序发送, 不打断当前轮
        if (chatFlowPrefs.sendMode === 'queue' && sessionBusy) {
          enqueueSend({ text: message, attachmentIds, localPrefs, skillIds: allowedSkillIds, modelId: selectedModelId })
          return
        }
        // 「立即发送」: 先停止当前轮(后端同时清空该会话排队项), 再发本条;
        // 停止失败直接抛出, 由上层提示并保留输入, 不进入发送
        if (interruptBeforeSend) {
          // 立即发送 = 打断当前轮: 先标注已打断, 再停止并发送新消息
          markRoundInterrupted()
          await stopSession()
          toast.info(t('chat.input.interrupted'))
        }
        const pending = sendMessage(message, attachmentIds, localPrefs, allowedSkillIds, selectedModelId)
        // 用户主动发起新一轮: 回到底部(仅此场景与首次进会话自动到底,
        // 回答流式输出期间不再抢滚动, 便于上滑查看历史)
        requestAnimationFrame(() => handleScrollToBottom())
        await pending
      } catch (e) {
        toast.error(e instanceof Error ? e.message : t('chat.detail.sendRetry'))
        throw e
      }
    },
    [
      enqueueSend,
      sendMessage,
      stopSession,
      markRoundInterrupted,
      handleScrollToBottom,
      t,
      interruptBeforeSend,
      sessionBusy,
      chatFlowPrefs.sendMode,
      modelId,
      canUseSkills,
      uiFeatures.model_chat_selector,
    ]
  )

  /** 反问卡片回答: 复用既有发送链路(等待态不打断当前轮) */
  const handleAskAnswer = useCallback(
    async (answer: string) => {
      await handleSend(answer, [])
    },
    [handleSend],
  )

  /** 排队发送(派活条「排到之后」专用): 固定入队语义, 同样等当前轮结束再发 */
  const handleQueueSend = useCallback(
    async (message: string) => {
      enqueueSend({ text: message, attachmentIds: [] })
    },
    [enqueueSend]
  )

  /** 无可用模型: 请求打开设置-自定义模型(左栏监听该事件, 不丢失当前会话) */
  const handleConfigureModels = useCallback(() => {
    window.dispatchEvent(new CustomEvent('app:open-settings', { detail: { section: 'customModel' } }))
  }, [])

  /** C1重试本轮: 取末轮用户消息原文重发(新轮次续跑, 不覆盖历史; 附件不随重试) */
  const handleRetry = useCallback(
    async (errorItemId: string) => {
      const errorIndex = timeline.findIndex((t) => t.id === errorItemId)
      const scope = errorIndex >= 0 ? timeline.slice(0, errorIndex) : timeline
      const lastUser = [...scope].reverse().find((t) => t.kind === 'user')
      const text = lastUser && lastUser.kind === 'user' ? lastUser.data.message : ''
      if (!text) {
        toast.error(t('chat.detail.noRetryMessage'))
        return
      }
      try {
        await sendMessage(
          text,
          [],
          undefined,
          undefined,
          uiFeatures.model_chat_selector ? (modelId ?? undefined) : undefined,
        )
      } catch (e) {
        toast.error(e instanceof Error ? e.message : t('chat.detail.retryFailed'))
      }
    },
    [timeline, sendMessage, t, modelId, uiFeatures.model_chat_selector]
  )

  // U1: 末轮用户消息(失败卡片"换个方式"对话框预填)
  const lastUserMessageText = useMemo(() => {
    const last = [...timeline].reverse().find((t) => t.kind === 'user')
    return last && last.kind === 'user' ? (last.data.message ?? '') : ''
  }, [timeline])

  // U1: 换个方式(用户改写后重新发起); P1-3 只读分支随消息提交审批模式
  const handleChangeApproach = useCallback((text: string, approvalMode?: string) => {
    const prefs = approvalMode ? { local_approval_mode: approvalMode } : undefined
    void sendMessage(
      text,
      [],
      prefs,
      undefined,
      uiFeatures.model_chat_selector ? (modelId ?? undefined) : undefined,
    ).catch((e) => {
      toast.error(e instanceof Error ? e.message : t('chat.detail.restartFailed'))
    })
  }, [sendMessage, t, modelId, uiFeatures.model_chat_selector])

  const handleViewAllFiles = useCallback(() => {
    refreshFiles()
    setFileListOpen(true)
  }, [refreshFiles])

  // U3 完成核对条的跳转：产物→文件列表；计划/时间线→回到底部（最新步骤与等待项都在底部）
  const handleCompletionJump = useCallback((jump: string) => {
    if (jump === 'files') {
      handleViewAllFiles()
      return
    }
    handleScrollToBottom()
  }, [handleViewAllFiles, handleScrollToBottom])

  const handleFileClick = useCallback((file: AttachmentFile) => {
    setPreviewFile(file)
    setPreviewTool(null)
  }, [])

  const handleToolClick = useCallback((tool: ToolEvent) => {
    const kind = getToolKind(tool)
    if (kind === 'message') return
    setPreviewTool(tool)
    setPreviewFile(null)
    // 用户手动点击历史工具: 切换为user模式,显示该工具的截图/输出而非VNC
    setPreviewSource('user')
  }, [])

  // P1-1 证据指针跳转: 文件→文件列表; 工具→该工具预览; 步骤/未收口→回到底部时间线
  const handleDeliveryJump = useCallback((kind: DeliveryItemKind, id: string) => {
    if (kind === 'file') {
      handleViewAllFiles()
      return
    }
    if (kind === 'tool') {
      const found = events.find((event) => event.type === 'tool'
        && (event.data as { tool_call_id?: string }).tool_call_id === id)
      if (found) {
        handleToolClick(found.data as ToolEvent)
        return
      }
    }
    handleScrollToBottom()
  }, [events, handleViewAllFiles, handleToolClick, handleScrollToBottom])

  const handleClosePreview = useCallback(() => {
    setPreviewFile(null)
    setPreviewTool(null)
  }, [])

  const handleJumpToLatest = useCallback(() => {
    const latest = findLatestTool(timeline)
    if (latest) {
      setPreviewTool(latest)
      setPreviewFile(null)
      // 跳转实时: 恢复auto模式,VNC粘性显示
      setPreviewSource('auto')
    }
    scrollContainerRef.current?.scrollTo({ top: scrollContainerRef.current.scrollHeight, behavior: motionEnabled ? 'smooth' : 'auto' })
  }, [timeline, motionEnabled])

  const handleOpenVNC = useCallback(() => {
    setVncOpen(true)
  }, [])

  const handleCloseVNC = useCallback(() => {
    setVncOpen(false)
    // 关闭 VNC 后跳转到最新工具,恢复auto模式
    const latest = findLatestTool(timeline)
    if (latest && isSessionActive) {
      setPreviewTool(latest)
      setPreviewFile(null)
      setPreviewSource('auto')
      setTimeout(() => {
        scrollContainerRef.current?.scrollTo({ top: scrollContainerRef.current.scrollHeight, behavior: motionEnabled ? 'smooth' : 'auto' })
      }, 100)
    }
  }, [timeline, isSessionActive, motionEnabled])

  const handleStop = useCallback(async () => {
    if (!session) return
    // 先标记该轮已打断: 立刻关掉执行/思考动效, 不等后端停止确认
    markRoundInterrupted()
    try {
      await stopSession()
      toast.success(t('chat.detail.stopped'))
    } catch (error) {
      // 停止失败: 会话仍在执行, 回滚「已打断」标记与动效抑制
      clearRoundInterrupted()
      toast.error(error instanceof Error ? error.message : t('chat.detail.stopFailed'))
    }
  }, [session, stopSession, t, markRoundInterrupted, clearRoundInterrupted])

  /**
   * 重命名会话标题
   *
   * renameSession 内部已做侧边栏列表的本地同步(不等 SSE 推送);
   * 详情页标题取自 useSessionDetail 的 session, 故成功后需 refresh 让标题栏即时生效。
   * 返回是否成功: 弹窗据此决定「关闭」还是「保持打开让用户重试」。
   */
  const handleRename = useCallback(async (newTitle: string): Promise<boolean> => {
    const ok = await renameSession(sessionId, newTitle)
    if (!ok) {
      toast.error(t('chat.detail.renameFailed'))
      return false
    }
    toast.success(t('chat.detail.renamed'))
    await refresh()
    return true
  }, [renameSession, sessionId, refresh, t])

  /**
   * 分叉任务(S2): 从最后一轮用户消息之前复制历史生成新任务。
   * 语义锚点由服务端解析;成功后跳转新任务(resume_message 非空则立即后台续跑)。
   * 返回是否成功: 弹窗据此决定「关闭」还是「保持打开让用户重试」。
   */
  const handleFork = useCallback(async function forkFromAnchor(resumeMessage: string, anchor = '@last_user_message'): Promise<boolean> {
    try {
      const result = await sessionApi.forkSession(sessionId, {
        before_event_id: anchor,
        resume_message: resumeMessage || undefined,
      })
      toast.success(t('chat.detail.forkCreated'))
      router.push(`/sessions/${result.session_id}`)
      return true
    } catch (err) {
      const msg = err instanceof Error ? err.message : t('chat.detail.unknownError')
      toast.error(t('chat.detail.forkFailed', { message: msg }))
      return false
    }
  }, [sessionId, router, t])

  // 分叉入口可见性(S2): 至少一轮用户消息才有"从最后一轮前重跑"的语义;
  // 只读模式(超管查看他人会话)不提供分叉(属主归原用户)
  const canFork = useMemo(() => {
    if (readOnly) return false
    // 必须读 useSessionDetail 归一化后的 events(state), 不能读 session.events:
    // REST 返回的是 {event, data} 原始结构, 其 .type 恒为 undefined,
    // 直接读 session.events 会让分叉入口永不显示(2026-11-10 部署验收实测)
    return events.some(
      (e) => e.type === 'message' && (e.data as { role?: string }).role === 'user',
    )
  }, [events, readOnly])

  if (!session) {
    return (
      <SessionDetailFallback
        loading={loading}
        error={error}
        hasInitialMessage={hasInitialMessage}
        initialTimeline={initialTimeline}
        onRetry={() => refresh()}
        onRelogin={() => void logout()}
        renderThinking={renderThinking}
      />
    )
  }

  // 单个时间线项渲染(总折叠条内外复用)
  const renderTimelineItem = (item: TimelineItem, index: number, executing = false) => {
    // thought 项: 检查后续是否存在 step/tool/assistant
    // (表示思考阶段已结束、行动已开始,触发 ThoughtBlock 延迟折叠)
    const hasFollowingAction =
      item.kind === 'thought' &&
      timeline.slice(index + 1).some(
        (t) => t.kind === 'step' || t.kind === 'tool' || t.kind === 'assistant'
      )
    return (
      <ChatMessage
        key={item.id}
        item={item}
        hasFollowingAction={hasFollowingAction}
        isActiveThought={index === activeThoughtIndex}
        processCompleted={processCompleted}
        executing={executing}
        autoExpandRunning={chatFlowPrefs.processDisplay === 'detailed'}
        sessionFiles={files}
        onViewAllFiles={handleViewAllFiles}
        onFileClick={handleFileClick}
        onToolClick={handleToolClick}
        onRetry={item.kind === 'error' && item.retryable && !readOnly
          ? () => handleRetry(item.id)
          : undefined}
        onResume={item.kind === 'error' && !readOnly && canFork
          ? function resumeFailedTurn() { void handleFork(t('chat.detail.resumePrompt'), item.resumeAnchor) }
          : undefined}
        onChangeApproach={item.kind === 'error' && !readOnly
          ? handleChangeApproach
          : undefined}
        lastUserMessage={lastUserMessageText}
        approachPresets={uiFeatures.failure_approach_presets}
        uiFeatures={{
          failureCard: uiFeatures.failure_card,
          modelChatSelector: uiFeatures.model_chat_selector,
          askUserOptions: uiFeatures.ask_user_options,
        }}
        onAskAnswer={
          !readOnly &&
          item.kind === 'assistant' &&
          item.data.is_ask === true &&
          item.id === lastAskItemId
            ? handleAskAnswer
            : undefined
        }
        onExtractSkill={!readOnly && canUseSkills && skillExtractionMode !== 'off' ? (msg) => setExtractMessageId(
          // 必须传后端事件真实id: 提炼接口按事件id定位该轮回答,
          // 传时间线合成id会匹配失败并退化为"会话最后一条回答"
          (typeof msg.data.event_id === 'string' && msg.data.event_id) || msg.id,
        ) : undefined}
      />
    )
  }

  return (
    <>
      <div
        className={cn(
          'flex flex-row h-full w-full overflow-hidden',
          motionEnabled && 'motion-session-enter',
        )}
      >
        {/* 主内容区 */}
        <div className="flex flex-col flex-1 min-w-0 h-full overflow-hidden">
          {/* 标题头通栏: 不受下方对话区的 max-width/padding 约束, 占满顶部 */}
          <div className="flex-shrink-0">
            <SessionHeader
              title={displayTitle}
              files={files}
              fileListOpen={fileListOpen}
              onFileListOpenChange={setFileListOpen}
              onFetchFiles={refreshFiles}
              onFileClick={handleFileClick}
              onOpenVNC={handleOpenVNC}
              isActive={isSessionActive}
              hasSandbox={hasSandbox}
              onRename={handleRename}
              onFork={handleFork}
              canFork={canFork}
            />
          </div>

          {/* 滚动容器占满整列宽度, 滚动条贴到页面最右侧;
              内容仍保持居中 768px 列, 用内层 padding 维持原视觉 */}
          <SessionConversation
            hasPreview={hasPreview}
            scrollContainerRef={scrollContainerRef}
            onChatScroll={handleChatScroll}
            onScrollToBottom={handleScrollToBottom}
            showScrollToBottom={showScrollToBottom}
            collaboration={collaboration}
            timeline={timeline}
            timelineUnits={timelineUnits}
            streaming={streaming}
            hasInitialMessage={hasInitialMessage}
            sessionStatus={session?.status}
            initialSendPending={initialSendPending}
            hasWaitStatus={!!waitStatus}
            activeRoundIndex={activeRoundIndex}
            interruptedRounds={interruptedRounds}
            deliveryEvidence={deliveryEvidence}
            deliveryEvidencePointer={uiFeatures.delivery_evidence_pointer}
            onDeliveryJump={handleDeliveryJump}
            completionCheck={completionCheck}
            readOnly={readOnly}
            onCompletionJump={handleCompletionJump}
            renderItem={renderTimelineItem}
            renderThinking={renderThinking}
            sessionId={sessionId}
            planSteps={planSteps}
            uiFeatures={uiFeatures}
            dispatchVisible={dispatchVisibility.visible}
            onQueueSend={handleQueueSend}
            projectId={resolveSessionProjectId(session?.project_id)}
            queuedSends={queuedSends}
            onRemoveQueuedSend={removeQueuedSend}
            onEditQueuedSend={handleEditQueuedSend}
            onMoveQueuedSend={moveQueuedSend}
            chatInputRef={chatInputRef}
            onSend={handleSend}
            modelId={modelId}
            onModelChange={setModelId}
            onConfigureModels={handleConfigureModels}
            scopePrefs={scopePrefs}
            kbIds={resolveConversationKbIds(session?.kb_ids, globalSession?.kb_ids)}
            isRunning={sessionBusy}
            onStop={handleStop}
            sendMode={chatFlowPrefs.sendMode}
          />
        </div>

        <SessionPreviewPanels
          isMobile={isMobile}
          previewFile={previewFile}
          resolvedPreviewTool={resolvedPreviewTool}
          previewSource={previewSource}
          isSessionActive={isSessionActive}
          hasSandbox={hasSandbox}
          vncOpen={vncOpen}
          sessionId={sessionId}
          onClosePreview={handleClosePreview}
          onJumpToLatest={handleJumpToLatest}
          onOpenVNC={handleOpenVNC}
        />
      </div>

      <SessionDetailOverlays
        sessionId={sessionId}
        vncOpen={vncOpen}
        onCloseVNC={handleCloseVNC}
        canUseSkills={canUseSkills}
        extractMessageId={extractMessageId}
        onCloseExtractSkill={() => setExtractMessageId(null)}
      />
    </>
  )
}
