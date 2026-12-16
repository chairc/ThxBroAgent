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
import { sessionApi } from '@/lib/api/session'
import { ApiError } from '@/lib/api/fetch'
import {
  normalizeEvent,
  normalizeEvents,
  appendEventWithStreaming,
  appendServerEvent,
  buildLocalUserMessageEvent,
  mergeServerEvents,
  messageDedupKey,
  describeQueuedEvent,
  upsertSessionFile,
} from '@/lib/session/session-events'
import type { FileEventPayload, QueuedEventPayload, SessionDetail, SSEEventData, SessionFile, ChatParams } from '@/lib/api/types'
import { notifySessionEnd, requestNotificationPermission } from '@/lib/ui/web-notify'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { resolveClientLocale } from '@/i18n/client'
import { translate } from '@/i18n/translate'
import { toast } from 'sonner'

export type UseSessionDetailResult = {
  session: SessionDetail | null
  files: SessionFile[]
  events: SSEEventData[]
  loading: boolean
  error: Error | null
  refresh: () => Promise<void>
  refreshFiles: () => Promise<void>
  sendMessage: (message: string, attachmentIds: string[], localPrefs?: Pick<ChatParams, 'local_approval_mode' | 'local_workspace_dirs'>, skillIds?: string[], modelId?: string) => Promise<void>
  stopSession: () => Promise<void>
  streaming: boolean
}

/**
 * P7.2 数据饥饿看门狗工厂: 仅"数据事件"重置计时(ping心跳不重置)。
 *
 * 与软超时(60s无事件含ping即断开)互补,覆盖"连接假活"场景:
 * 连接未被关闭、ping comment帧持续到达(软超时永不触发),但数据事件
 * 被中间层缓冲/丢弃(如HTTP/1.0网关缓冲流式响应)——页面会永远停在
 * 旧状态(生产会话0c593557复现:后端已完成,前端一直"运行中")。
 *
 * 后端在任务静默期每60秒发送软警告MessageEvent,健康流的数据事件间隔
 * 不会超过120秒;超时即判定数据通道异常,触发对账恢复。
 */
function createDataWatchdog(timeoutMs: number, onStarve: () => void) {
  let timer: ReturnType<typeof setTimeout> | null = null
  return {
    /** 数据事件到达时调用,重置饥饿计时 */
    reset() {
      if (timer) clearTimeout(timer)
      timer = setTimeout(() => {
        timer = null
        onStarve()
      }, timeoutMs)
    },
    /** 流结束/清理时调用,取消计时 */
    clear() {
      if (timer) {
        clearTimeout(timer)
        timer = null
      }
    },
  }
}

/** 数据饥饿判定阈值: 后端静默期软警告间隔60s,2倍余量 */
const _DATA_STARVATION_TIMEOUT_MS = 120_000

/** 未完结文件(SYNCING/PENDING)轮询补拉间隔: 兜底SSE-only file事件缺失场景 */
const _UNFINISHED_FILE_POLL_INTERVAL_MS = 10_000

/**
 * 任务详情：拉取会话详情与文件列表，管理事件列表；
 * 未完成任务会通过 chat 空 body 流式拉取事件，发送消息时通过 chat 带 body 流式追加事件。
 */
export function useSessionDetail(
  sessionId: string | null,
  initialSkipEmptyStream?: boolean,
  /**
   * 来自全局会话列表(SessionsProvider SSE推送)的当前会话状态。
   * 用于跨浏览器/跨标签页同步: 当其他浏览器在本会话发送新消息时,
   * 全局状态会从 completed → running, 本地需据此启动空流接收新事件。
   * 不传则不启用跨浏览器同步(向后兼容)。
   */
  globalStatus?: string
): UseSessionDetailResult {
  const uiFeatures = useUiFeatures()
  const [session, setSession] = useState<SessionDetail | null>(null)
  const [files, setFiles] = useState<SessionFile[]>([])
  const [events, setEvents] = useState<SSEEventData[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<Error | null>(null)
  const [streaming, setStreaming] = useState(false)
  const [skipEmptyStream, setSkipEmptyStream] = useState(initialSkipEmptyStream || false)
  const emptyStreamCleanupRef = useRef<(() => void) | null>(null)
  const messageStreamCleanupRef = useRef<(() => void) | null>(null)
  const isSendMessageRef = useRef(false)
  const lastEventIdRef = useRef<string | null>(null)
  // 空流重连次数: 防止SSE流立即结束导致的无限重连空转
  // 收到有效事件时重置为0; 达到_MAX_EMPTY_STREAM_RETRIES后停止重连并刷新会话状态
  const emptyStreamRetryCountRef = useRef(0)
  // P6.1: 空流60s无事件超时定时器(stopEmptyStream/重连时需清理)
  const emptyStreamNoEventTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  // P7.2: 空流数据饥饿看门狗实例(stopEmptyStream时需清理,防止停止后误触发自愈)
  const emptyStreamDataWatchdogRef = useRef<ReturnType<typeof createDataWatchdog> | null>(null)
  // 用 ref 存储 startEmptyStream 引用，解决 useCallback 自引用问题
  const startEmptyStreamRef = useRef<() => void>(() => {})
  // 用 ref 存储 refresh 引用，解决 startEmptyStream(先定义)引用 refresh(后定义)的TDZ问题
  const refreshRef = useRef<() => Promise<void>>(() => Promise.resolve())
  // session状态ref: 实时跟踪当前session.status,供回调函数(onError等)读取最新值
  // 避免闭包捕获旧state: sendMessage的onError在SSE_STREAM_END时需判断是否为waiting状态
  const sessionStatusRef = useRef<string | null>(null)
  // 停止请求标记: 用户点击停止后,阻止空流重连直到refresh完成
  // 根因: stop后SSE流关闭,refresh尚未完成时session.status仍为running,
  // 空流误启动→后端返回DoneEvent→SSE_STREAM_END→重连,形成重复输出
  const stopRequestedRef = useRef(false)
  // 上一次全局会话状态(跨浏览器同步用): 记录globalStatus上一次的值,
  // 用于检测状态变化(completed→running)以触发空流启动
  const prevGlobalStatusRef = useRef<string | undefined>(undefined)

  // 空流最大重连次数: 超过此值认为会话异常(如后端task过期但状态未更新),
  // 停止重连避免高频空转,改为刷新会话状态让前端自行判断是否继续
  const _MAX_EMPTY_STREAM_RETRIES = 5

  // P6.1: 空流无事件超时(毫秒),与消息流的P4.9保护保持一致。
  // 根因(生产已复现): 空流连接僵死时既无事件也无心跳回调,且空流此前无超时保护,
  // 页面会冻结在旧状态直到手动刷新。
  const _EMPTY_STREAM_NO_EVENT_TIMEOUT_MS = 60000

  // 文件列表刷新ref: appendEvent(done兜底)通过ref引用后定义的refreshFiles
  const refreshFilesRef = useRef<() => Promise<void>>(() => Promise.resolve())

  // 会话标题ref: appendEvent终局通知(S2)读取, 避免依赖session state重造memo
  const sessionTitleRef = useRef<string | undefined>(undefined)
  // 标题事件早于详情加载完成时暂存,避免session为null时丢弃导致"刷新后才显示"
  const pendingTitleRef = useRef<string | null>(null)

  // P1文件晚到兜底: done后延迟补拉文件列表(2s覆盖常见秒级上传,15s覆盖退避窗口)
  const scheduleDelayedFileRefresh = useCallback(() => {
    window.setTimeout(() => { void refreshFilesRef.current() }, 2000)
    window.setTimeout(() => { void refreshFilesRef.current() }, 15000)
  }, [])

  const appendEvent = useCallback((ev: SSEEventData) => {
    let evToAppend = ev
    if (ev.data && typeof ev.data === 'object' && ('event' in ev.data || 'type' in ev.data) && 'data' in ev.data) {
      const normalized = normalizeEvent(ev.data as { event?: string; type?: string; data?: unknown })
      if (normalized) evToAppend = normalized
    }

    const eventId = (evToAppend.data as { event_id?: string })?.event_id
    if (eventId) lastEventIdRef.current = eventId

    // 收到有效事件说明流正常,重置空流重连计数器
    // 但done/error是结束事件,流即将关闭,不应重置计数器:
    // 否则后端task为None时,空流每次收到DoneEvent→重置计数器→SSE_STREAM_END
    // 重连从0+1=1开始→又收到DoneEvent→又重置→永远达不到_MAX_EMPTY_STREAM_RETRIES上限,
    // 形成每500ms一次的无限重连空转(日志实测每秒多次POST /chat请求)。
    if (evToAppend.type !== 'done' && evToAppend.type !== 'error') {
      emptyStreamRetryCountRef.current = 0
    }

    // P2文件状态事件: 按文件版本更新实时列表(同步中→已就绪→已丢失)。
    // 状态型事件不进入对话时间线(历史回放由files接口提供终态)。
    if (evToAppend.type === 'file') {
      const payload = evToAppend.data as FileEventPayload
      const nextFile = payload?.file
      if (nextFile?.id || nextFile?.filepath) {
        setFiles(function updateVersion(files) {
          return upsertSessionFile(files, nextFile)
        })
      }
      return
    }

    // 流式delta聚合：is_streaming=true 增量chunk合并到最后一条流式消息；
    // is_final=true 最终答案替换流式累积内容；其余消息直接追加。
    // event_id去重: 防止SSE重连时后端replay_missed_events回退补发已存在事件,
    // 导致前端重复追加同一事件(会话完成后空流重连每次补发10条→无限重复输出)。
    // 去重键解析规则见 session-events.messageDedupKey(REST历史与SSE重放
    // event_id两侧失配的回退兜底,会话09b35190实锤)。
    setEvents((prev) => {
      const dedupKey = messageDedupKey(evToAppend.type, evToAppend.data as { event_id?: string; id?: string; is_streaming?: boolean } | undefined)
      if (dedupKey) {
        const exists = prev.some((e) => messageDedupKey(e.type, e.data as { event_id?: string; id?: string; is_streaming?: boolean } | undefined) === dedupKey)
        if (exists) return prev
      }
      return appendServerEvent(prev, evToAppend)
    })

    // 更新会话标题
    if (evToAppend.type === 'title' && evToAppend.data && typeof (evToAppend.data as { title?: string }).title === 'string') {
      const nextTitle = (evToAppend.data as { title: string }).title
      // 记录待应用标题: 详情尚未加载(session=null)时也不能丢,refresh落库后补应用
      pendingTitleRef.current = nextTitle
      sessionTitleRef.current = nextTitle
      setSession((prev) => (prev ? { ...prev, title: nextTitle } : prev))
    }

    // 监听事件更新会话状态
    if (evToAppend.type === 'step') {
      const stepData = evToAppend.data as { status?: string }
      if (stepData.status === 'running') {
        sessionStatusRef.current = 'running'
        setSession((prev) => prev ? { ...prev, status: 'running' } : null)
      }
      if (stepData.status === 'waiting') {
        sessionStatusRef.current = 'waiting'
        setSession((prev) => prev ? { ...prev, status: 'waiting' } : null)
        setStreaming(false)
      }
    }

    // message_ask_user calling → 等待用户输入，切换为 waiting
    if (evToAppend.type === 'tool') {
      const toolData = evToAppend.data as { function?: string; status?: string; success?: boolean }
      if (toolData.function === 'message_ask_user' && toolData.status === 'calling') {
        sessionStatusRef.current = 'waiting'
        setSession((prev) => prev ? { ...prev, status: 'waiting' } : null)
        setStreaming(false)
      }
      // BE: web会话本机文件交付成功 → 补拉文件列表(附件已随交付回调入
      // session.files, 先于CALLED事件落库; 短延迟兜底网络回程, done兜底仍在)
      if (
        toolData.function === 'local_upload_file' &&
        toolData.status === 'called' &&
        toolData.success !== false
      ) {
        window.setTimeout(() => { void refreshFilesRef.current() }, 1200)
      }
    }

    // P1-3 排队回执: 服务端确认入队后才提示位次(不做前端预判)。
    // 回执不进入时间线(无执行内容),乐观回显保留到派发时按内容去重;
    // 复位发送中标记与流式状态,避免后续事件被误判为本轮发送。
    if (evToAppend.type === 'queued') {
      if (uiFeatures.session_input_trigger) {
        toast.success(describeQueuedEvent(evToAppend.data as QueuedEventPayload))
      }
      isSendMessageRef.current = false
      setStreaming(false)
      return
    }

    // wait 事件 → 等待用户输入
    if (evToAppend.type === 'wait') {
      sessionStatusRef.current = 'waiting'
      setSession((prev) => prev ? { ...prev, status: 'waiting' } : null)
      setStreaming(false)
    }

    // done 事件时更新为 completed
    // 但waiting状态不覆盖: ask_user等待用户回复时,空流重连收到的DoneEvent
    // 仅表示SSE流关闭(后端WAITING分支yield DoneEvent),不代表会话真正完成。
    // 覆盖为completed会导致用户无法续接会话,且触发空流重连循环。
    if (evToAppend.type === 'done') {
      // 同步ref: waiting状态不覆盖,其他状态更新为completed
      if (sessionStatusRef.current !== 'waiting') {
        sessionStatusRef.current = 'completed'
      }
      // S2终局通知: 页面不可见时浏览器通知/标题角标(waiting续接的流关闭不算终局)
      if (sessionStatusRef.current === 'completed') {
        notifySessionEnd('done', sessionTitleRef.current)
      }
      setSession((prev) => {
        if (!prev) return null
        if (prev.status === 'waiting') return prev
        return { ...prev, status: 'completed' }
      })
      // P1文件晚到兜底: done不再等待后台上传完成,延迟补拉文件列表呈现最终状态
      // (SYNCING→SYNCED的file事件仅实时流可见,补拉覆盖流已关闭的场景)
      scheduleDelayedFileRefresh()
    }

    // error 事件时也可以认为任务结束
    if (evToAppend.type === 'error') {
      sessionStatusRef.current = 'completed'
      notifySessionEnd('error', sessionTitleRef.current)
      setSession((prev) => prev ? { ...prev, status: 'completed' } : null)
    }
  }, [scheduleDelayedFileRefresh, uiFeatures.session_input_trigger])

  // P6.2: 空流断流后的自愈兜底: refresh拉取最新状态,若会话仍在运行则重启空流。
  // 直接调用而非依赖session?.status effect: status值未变化时effect不会重触发,
  // 此前重试耗尽路径只refresh不重启,页面会冻结到手动刷新(生产已复现)。
  // 每轮自愈至少间隔一轮退避(≥15.5s)+一次GET,不会高频空转;若后端任务已丢失,
  // chat接口会将孤儿会话标记为completed,下一轮refresh后自愈自然终止。
  const scheduleEmptyStreamSelfHeal = useCallback(() => {
    void refreshRef.current().then(() => {
      if (
        sessionStatusRef.current === 'running' &&
        !isSendMessageRef.current &&
        !stopRequestedRef.current
      ) {
        startEmptyStreamRef.current()
      }
    })
  }, [])

  const startEmptyStream = useCallback(() => {
    if (!sessionId) return
    // waiting状态不启动空流: ask_user等待用户回复时,SSE关闭是正常行为。
    // 启动空流会导致后端WAITING分支yield DoneEvent→前端SSE_STREAM_END→重连,形成循环。
    if (sessionStatusRef.current === 'waiting') return
    // completed状态不启动空流: 会话已完成,后端task=None→yield未持久化DoneEvent→
    // SSE_STREAM_END→重连(500ms延迟内effect cleanup可能尚未执行)→startEmptyStream
    // 再次通过→无限循环。每次重连后端回退补发10条事件→前端重复输出。
    if (sessionStatusRef.current === 'completed') return
    // 停止请求中不启动空流: 用户点击停止后,refresh完成前session.status仍为running,
    // 空流误启动会触发重复POST /chat请求,造成UI重复输出。
    if (stopRequestedRef.current) return
    if (emptyStreamCleanupRef.current) {
      emptyStreamCleanupRef.current()
      emptyStreamCleanupRef.current = null
    }

    // P6.1: 空流无事件超时保护(与消息流P4.9同款)。
    // 60秒内未收到任何事件或ping心跳时,主动断开僵死连接并refresh+按需重启,
    // 防止页面长时间冻结在旧状态直到手动刷新。
    const clearNoEventTimer = () => {
      if (emptyStreamNoEventTimerRef.current) {
        clearTimeout(emptyStreamNoEventTimerRef.current)
        emptyStreamNoEventTimerRef.current = null
      }
    }
    const resetNoEventTimer = () => {
      clearNoEventTimer()
      emptyStreamNoEventTimerRef.current = setTimeout(() => {
        console.warn('Empty stream: no events for 60s, disconnecting and refreshing session state')
        emptyStreamNoEventTimerRef.current = null
        if (emptyStreamCleanupRef.current) {
          emptyStreamCleanupRef.current()
          emptyStreamCleanupRef.current = null
        }
        scheduleEmptyStreamSelfHeal()
      }, _EMPTY_STREAM_NO_EVENT_TIMEOUT_MS)
    }
    resetNoEventTimer()

    // P7.2: 数据饥饿硬看门狗 —— 与上方软超时互补,覆盖"连接假活":
    // ping持续到达(软超时永不触发)但数据事件被中间层缓冲/丢弃时,
    // 120秒无数据事件即强制断开并走对账自愈(生产0c593557:后端完成,前端卡运行中)。
    const dataWatchdog = createDataWatchdog(_DATA_STARVATION_TIMEOUT_MS, () => {
      console.warn('Empty stream: no data events for 120s (connection falsely alive), forcing disconnect and reconciliation recovery')
      if (emptyStreamCleanupRef.current) {
        emptyStreamCleanupRef.current()
        emptyStreamCleanupRef.current = null
      }
      scheduleEmptyStreamSelfHeal()
    })
    dataWatchdog.reset()
    emptyStreamDataWatchdogRef.current = dataWatchdog

    emptyStreamCleanupRef.current = sessionApi.chat(
      sessionId,
      { event_id: lastEventIdRef.current || undefined },
      (ev) => {
        resetNoEventTimer()
        dataWatchdog.reset()
        appendEvent(ev)
        // done/error为结束事件,流即将关闭,无需继续计时
        if (ev.type === 'done' || ev.type === 'error') {
          clearNoEventTimer()
          dataWatchdog.clear()
        }
      },
      (err) => {
        clearNoEventTimer()
        dataWatchdog.clear()
        if (err.name === 'AbortError') {
          return
        }
        // 401 认证失败不重连，由 401 拦截器处理跳转
        if (err instanceof ApiError && err.code === 401) {
          emptyStreamCleanupRef.current = null
          return
        }
        // 流正常结束（服务端关闭连接），延迟重连
        if (err.message === 'SSE_STREAM_END') {
          emptyStreamCleanupRef.current = null
          // 已完成/等待状态的会话不重连:
          // - completed: 会话已结束,后端yield未持久化DoneEvent(不在DB中),
          //   重连时replay_missed_events找不到event_id→回退补发最近10条→重复输出
          // - waiting: ask_user等待回复,SSE关闭正常,重连会形成循环
          if (
            sessionStatusRef.current === 'completed' ||
            sessionStatusRef.current === 'waiting'
          ) {
            return
          }
          // 重连次数限制: 防止后端task过期但会话状态仍RUNNING时无限重连空转
          // 达到上限后停止重连,刷新会话状态;若刷新后仍在运行则重启空流(慢速自愈)
          emptyStreamRetryCountRef.current += 1
          if (emptyStreamRetryCountRef.current > _MAX_EMPTY_STREAM_RETRIES) {
            console.warn(
              `Empty stream reconnect limit reached (${_MAX_EMPTY_STREAM_RETRIES} times), stopping reconnect and refreshing session state`
            )
            emptyStreamRetryCountRef.current = 0
            scheduleEmptyStreamSelfHeal()
            return
          }
          // 指数退避: 500ms → 1000ms → 2000ms → 4000ms → 8000ms
          const delay = Math.min(500 * Math.pow(2, emptyStreamRetryCountRef.current - 1), 8000)
          setTimeout(() => {
            if (!emptyStreamCleanupRef.current && !isSendMessageRef.current) {
              startEmptyStreamRef.current()
            }
          }, delay)
          return
        }
        // P6.2: 实际错误不永久放弃。
        // 此前仅console.warn即静默死亡,一次网络抖动就会让页面冻结到手动刷新(生产已复现)。
        // 改为与STREAM_END一致的退避重连;耗尽上限后refresh自愈,形成慢速轮询兜底。
        console.warn('Session detail empty stream error:', err)
        emptyStreamCleanupRef.current = null
        if (
          sessionStatusRef.current === 'completed' ||
          sessionStatusRef.current === 'waiting'
        ) {
          return
        }
        emptyStreamRetryCountRef.current += 1
        if (emptyStreamRetryCountRef.current > _MAX_EMPTY_STREAM_RETRIES) {
          console.warn(
            `Empty stream error reconnect limit reached (${_MAX_EMPTY_STREAM_RETRIES} times), falling back to refresh-based self-healing`
          )
          emptyStreamRetryCountRef.current = 0
          scheduleEmptyStreamSelfHeal()
          return
        }
        const delay = Math.min(500 * Math.pow(2, emptyStreamRetryCountRef.current - 1), 8000)
        setTimeout(() => {
          if (!emptyStreamCleanupRef.current && !isSendMessageRef.current) {
            startEmptyStreamRef.current()
          }
        }, delay)
      },
      // P6.1: SSE comment帧(ping,每15秒)重置无事件超时计时器,连接活跃时不误杀
      resetNoEventTimer
    )
  }, [sessionId, appendEvent, scheduleEmptyStreamSelfHeal])

  // 保持 ref 与最新函数同步（在 effect 中赋值避免渲染期间访问 ref）
  useEffect(() => {
    startEmptyStreamRef.current = startEmptyStream
  }, [startEmptyStream])

  const stopEmptyStream = useCallback(() => {
    // P6.1: 同步清理无事件超时定时器,防止停止后误触发自愈
    if (emptyStreamNoEventTimerRef.current) {
      clearTimeout(emptyStreamNoEventTimerRef.current)
      emptyStreamNoEventTimerRef.current = null
    }
    // P7.2: 同步清理数据饥饿看门狗
    emptyStreamDataWatchdogRef.current?.clear()
    emptyStreamDataWatchdogRef.current = null
    if (emptyStreamCleanupRef.current) {
      emptyStreamCleanupRef.current()
      emptyStreamCleanupRef.current = null
    }
  }, [])

  const normalizeFileList = useCallback((raw: unknown): SessionFile[] => {
    if (Array.isArray(raw)) return raw as SessionFile[]
    if (raw && typeof raw === 'object' && 'files' in raw && Array.isArray((raw as { files: unknown }).files)) {
      return (raw as { files: SessionFile[] }).files
    }
    if (raw && typeof raw === 'object' && 'data' in raw && Array.isArray((raw as { data: unknown }).data)) {
      return (raw as { data: SessionFile[] }).data
    }
    return []
  }, [])

  const refresh = useCallback(async () => {
    if (!sessionId) return
    setError(null)
    try {
      const [detail, fileListRaw] = await Promise.all([
        sessionApi.getSessionDetail(sessionId),
        sessionApi.getSessionFiles(sessionId),
      ])
      setSession(detail)
      // 同步sessionStatusRef: refresh从API获取最新状态,ref需与之一致
      sessionStatusRef.current = detail?.status ?? null
      // S2: 会话标题同步给终局通知(后台标签完成/失败通知的文案)
      sessionTitleRef.current = detail?.title
      // 标题事件可能早于首次详情加载: 若服务端仍是占位标题,补应用已收到的标题,
      // 避免当前对话标题停留在"新对话"直到手动刷新(左侧列表已更新场景)
      const pendingTitle = pendingTitleRef.current
      if (pendingTitle && (!detail?.title || detail.title === '新对话')) {
        setSession((prev) => (prev ? { ...prev, title: pendingTitle } : prev))
        sessionTitleRef.current = pendingTitle
      }
      pendingTitleRef.current = null
      setFiles(normalizeFileList(fileListRaw))
      const rawEvents = (detail as { events?: unknown }).events
      if (rawEvents && Array.isArray(rawEvents) && rawEvents.length > 0) {
        const normalized = normalizeEvents(rawEvents)
        // 合并保留未被服务器回显的乐观副本: refresh期间用户消息回显不闪断
        setEvents((prev) => mergeServerEvents(prev, normalized))
        const lastEvId = (normalized[normalized.length - 1]?.data as { event_id?: string })?.event_id
        if (lastEvId) lastEventIdRef.current = lastEvId
      }
    } catch (e) {
      setError(e instanceof Error ? e : new Error(translate(resolveClientLocale(), 'sessions.loadFailed')))
    } finally {
      setLoading(false)
    }
  }, [sessionId, normalizeFileList])

  // 保持 refreshRef 与最新 refresh 同步(startEmptyStream 通过 ref 引用 refresh)
  useEffect(() => {
    refreshRef.current = refresh
  }, [refresh])

  const refreshFiles = useCallback(async () => {
    if (!sessionId) return
    try {
      const fileListRaw = await sessionApi.getSessionFiles(sessionId)
      setFiles(normalizeFileList(fileListRaw))
    } catch (e) {
      console.error('Failed to refresh file list:', e)
    }
  }, [sessionId, normalizeFileList])

  // 保持 refreshFilesRef 与最新 refreshFiles 同步(done兜底通过ref延迟调用)
  useEffect(() => {
    refreshFilesRef.current = refreshFiles
  }, [refreshFiles])

  // 晚到文件状态兜底: file事件为SSE-only不落库,done后延迟补拉(2s/15s)仅覆盖
  // 秒级上传;上传晚于该窗口完成(退避重试/页面错过done事件)时,files将停在
  // SYNCING/PENDING且无任何事件驱动更新,徽标永久卡"同步中"直到手动刷新。
  // 存在未完结文件时轮询补拉文件列表,全部到达终态(SYNCED/LOST/FAILED)后自动停止。
  useEffect(() => {
    if (!sessionId) return
    const hasUnfinished = files.some(
      (f) => f.sync_status === 'SYNCING' || f.sync_status === 'PENDING'
    )
    if (!hasUnfinished) return
    const timer = window.setInterval(() => {
      void refreshFilesRef.current()
    }, _UNFINISHED_FILE_POLL_INTERVAL_MS)
    return () => window.clearInterval(timer)
  }, [sessionId, files])

  // sessionId 变化时拉取数据
  useEffect(() => {
    if (!sessionId) {
      return
    }
    // eslint-disable-next-line react-hooks/set-state-in-effect -- mount 数据获取是合法模式
    refresh()
    return () => {
      // 切换会话时清理旧会话的所有SSE连接和状态,防止资源泄漏
      // 不清理messageStream会导致旧会话SSE继续运行,新会话isSendMessageRef=true→空流不启动
      stopEmptyStream()
      if (messageStreamCleanupRef.current) {
        messageStreamCleanupRef.current()
        messageStreamCleanupRef.current = null
      }
      isSendMessageRef.current = false
      emptyStreamRetryCountRef.current = 0
      // 重置全局状态跟踪: 切换会话后新会话首次加载不应触发跨浏览器同步
      prevGlobalStatusRef.current = undefined
    }
  }, [sessionId, refresh, stopEmptyStream])

  // sessionId 清空时重置状态（独立 effect，仅当 sessionId 为 null 时执行）
  useEffect(() => {
    if (sessionId) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- sessionId 清空时需同步重置所有状态
    setLoading(false)
    setSession(null)
    setFiles([])
    setEvents([])
    setError(null)
    pendingTitleRef.current = null
    stopEmptyStream()
  }, [sessionId, stopEmptyStream])

  useEffect(() => {
    if (!sessionId || !session) return
    const status = session.status
    // 同步sessionStatusRef: 供回调函数(onError/startEmptyStream)读取最新状态
    sessionStatusRef.current = status
    const completed = status === 'completed'
    const waiting = status === 'waiting'
    // completed/waiting状态不启动空流:
    // - completed: 会话已完成,无需SSE
    // - waiting: ask_user等待用户回复,SSE关闭是正常行为,启动空流会导致重连循环
    if (!completed && !waiting && !isSendMessageRef.current && !skipEmptyStream) {
      startEmptyStream()
    }
    return () => {
      stopEmptyStream()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- session 对象引用频繁变化，仅依赖 status 即可
  }, [sessionId, session?.status, skipEmptyStream, startEmptyStream, stopEmptyStream])

  // 跨浏览器/跨标签页会话状态同步
  // 根因: 会话在浏览器A完成后(completed), 空流停止; 浏览器B发新消息时全局状态变running,
  // 但浏览器A本地session.status仍为completed, 不会启动空流, 导致新事件无法实时显示。
  // 解决: 监听globalStatus(来自SessionsProvider的SSE推送), 检测到completed→running变化时,
  // 更新本地状态并启动空流; 检测到running→completed变化时, refresh获取最终结果。
  useEffect(() => {
    if (!sessionId || !globalStatus) return
    // 用户正在发送消息时不同步: 本地已通过sendMessage启动SSE流, 全局状态变化是本地动作的回显
    if (isSendMessageRef.current) {
      prevGlobalStatusRef.current = globalStatus
      return
    }
    // 停止请求中不同步: 用户主动停止, 不应由全局状态重启空流
    if (stopRequestedRef.current) {
      prevGlobalStatusRef.current = globalStatus
      return
    }
    const prevStatus = prevGlobalStatusRef.current
    // 首次记录: 仅初始化ref, 不触发动作(避免页面加载时误触发)
    if (prevStatus === undefined) {
      prevGlobalStatusRef.current = globalStatus
      return
    }
    // 状态未变化: 无操作
    if (prevStatus === globalStatus) return

    // completed/waiting → running: 其他浏览器发送了新消息, 需启动空流接收新事件
    // 刷新获取已持久化的新事件(如用户消息), 然后启动空流接收实时事件
    if (globalStatus === 'running' && sessionStatusRef.current !== 'running') {
      sessionStatusRef.current = 'running'
      setSession((prev) => prev ? { ...prev, status: 'running' } : null)
      // 先refresh拉取已持久化事件(用户消息等), 再启动空流接收后续实时事件
      // refresh内部会设置lastEventIdRef, 空流据此增量拉取, 避免重复事件
      void refreshRef.current().then(() => {
        // refresh后若仍为running(非waiting/completed), 启动空流
        // startEmptyStream内部会检查sessionStatusRef, 此处已设为running
        if (sessionStatusRef.current === 'running' && !isSendMessageRef.current) {
          startEmptyStreamRef.current()
        }
      })
    }
    // running → completed: 其他浏览器的会话已完成, refresh获取最终结果
    else if (globalStatus === 'completed' && sessionStatusRef.current === 'running') {
      void refreshRef.current()
    }
    // running → waiting: 其他浏览器会话进入等待用户输入, 同步状态
    else if (globalStatus === 'waiting' && sessionStatusRef.current !== 'waiting') {
      sessionStatusRef.current = 'waiting'
      setSession((prev) => prev ? { ...prev, status: 'waiting' } : null)
      setStreaming(false)
      void refreshRef.current()
    }

    prevGlobalStatusRef.current = globalStatus
  }, [sessionId, globalStatus])

  // 组件卸载时清理消息流
  useEffect(() => {
    return () => {
      if (messageStreamCleanupRef.current) {
        messageStreamCleanupRef.current()
        messageStreamCleanupRef.current = null
      }
    }
  }, [])

  const sendMessage = useCallback(
    async (message: string, attachmentIds: string[], localPrefs?: Pick<ChatParams, 'local_approval_mode' | 'local_workspace_dirs'>, skillIds?: string[], modelId?: string) => {
      if (!sessionId) return
      stopEmptyStream()
      // S2: 用户手势内请求通知授权(完成/失败时后台标签可触达; 拒绝则角标降级)
      void requestNotificationPermission()
      // 清理已有的消息流连接（如 waiting 状态时用户再次发送）
      if (messageStreamCleanupRef.current) {
        messageStreamCleanupRef.current()
        messageStreamCleanupRef.current = null
      }
      // 发送消息时，清除跳过空流的标记
      setSkipEmptyStream(false)
      isSendMessageRef.current = true
      setStreaming(true)

      // P7.1: 乐观回显用户消息 —— 发起即显示,不等后端SSE回推role=user事件。
      // 后端回显(或refresh拉到持久化事件)后由appendServerEvent按内容去重,
      // 消除新会话首屏"只见思考中、不见我的消息"的空白窗口。
      setEvents((prev) => appendEventWithStreaming(prev, buildLocalUserMessageEvent(message)))

      // 立即更新状态为 running，不等待 SSE 事件
      sessionStatusRef.current = 'running'
      setSession((prev) => prev ? { ...prev, status: 'running' } : null)

      // P4.9: SSE流无事件超时保护
      // 当SSE流创建成功但60秒内未收到任何事件时(如Nginx路由到不同API实例、网络断连),
      // 自动调用refresh()获取最新会话状态,避免用户长时间无反馈需手动刷新。
      // 收到任意事件(含心跳)时重置计时器;收到done/error时清除计时器。
      const _SSE_NO_EVENT_TIMEOUT_MS = 60000
      let noEventTimer: ReturnType<typeof setTimeout> | null = null
      const clearNoEventTimer = () => {
        if (noEventTimer) { clearTimeout(noEventTimer); noEventTimer = null }
      }
      // 对账恢复: 断开当前流 + refresh拉取真实状态 + 仍运行则重启空流续收事件
      const recoverFromStalledStream = (reason: string) => {
        console.warn(reason)
        clearNoEventTimer()
        isSendMessageRef.current = false
        setStreaming(false)
        if (messageStreamCleanupRef.current) {
          messageStreamCleanupRef.current()
          messageStreamCleanupRef.current = null
        }
        void refreshRef.current().then(() => {
          if (
            sessionStatusRef.current === 'running' &&
            !isSendMessageRef.current &&
            !stopRequestedRef.current
          ) {
            startEmptyStreamRef.current()
          }
        })
      }
      const resetNoEventTimer = () => {
        clearNoEventTimer()
        noEventTimer = setTimeout(() => {
          recoverFromStalledStream('SSE stream: no events for 60s, performing reconciliation recovery')
        }, _SSE_NO_EVENT_TIMEOUT_MS)
      }
      resetNoEventTimer()

      // P7.2: 数据饥饿硬看门狗 —— ping存活(软超时被持续重置)但120秒无数据事件时,
      // 判定数据通道被中间层缓冲/丢弃(连接假活),强制对账恢复。
      const dataWatchdog = createDataWatchdog(
        _DATA_STARVATION_TIMEOUT_MS,
        () => recoverFromStalledStream('SSE message stream: no data events for 120s (connection falsely alive), forcing reconciliation recovery')
      )
      dataWatchdog.reset()

      const onEvent = (ev: SSEEventData) => {
        resetNoEventTimer()
        dataWatchdog.reset()
        appendEvent(ev)
        if (ev.type === 'done') {
          clearNoEventTimer()
          dataWatchdog.clear()
          setStreaming(false)
          isSendMessageRef.current = false
          // 清理消息流的 cleanup
          if (messageStreamCleanupRef.current) {
            messageStreamCleanupRef.current()
            messageStreamCleanupRef.current = null
          }
          // 触发重新渲染,appendEvent已将status更新为completed,
          // 下方effect(session?.status依赖)检测到completed后不会启动空流,
          // 并通过cleanup停止已有空流。避免done后无意义空流请求(每次收到DoneEvent)。
          setSession((prev) => prev ? { ...prev } : null)
        }
      }
      const messageStreamCleanup = sessionApi.chat(
        sessionId,
        // W2: 会话级本地节点作用域随消息提交(工作空间/审批模式, 缺省不带=节点默认)
        {
          message,
          attachments: attachmentIds,
          ...(localPrefs || {}),
          ...(skillIds?.length ? { skill_ids: skillIds } : {}),
          // U11: 显式选择的模型ID; 缺省不带, 由后端按默认模型解析(开关关闭时恒不带)
          ...(modelId ? { model_id: modelId } : {}),
        },
        onEvent,
        (err) => {
          clearNoEventTimer()
          dataWatchdog.clear()
          if (err.name === 'AbortError') {
            clearNoEventTimer()
            setStreaming(false)
            isSendMessageRef.current = false
            return
          }
          // 401 认证失败不重连，由 401 拦截器处理跳转
          if (err instanceof ApiError && err.code === 401) {
            clearNoEventTimer()
            setStreaming(false)
            isSendMessageRef.current = false
            if (messageStreamCleanupRef.current) {
              messageStreamCleanupRef.current()
              messageStreamCleanupRef.current = null
            }
            return
          }
          // P4.9: SSE流断开时重置(非清除)超时定时器
          // 空流重连期间保持超时保护: 若空流收到事件会重置计时器;
          // 若空流也失败,60秒后自动refresh()兜底,避免用户需手动刷新。
          resetNoEventTimer()
          // 流正常结束（服务端关闭连接），重置状态并启动空流监听后续事件
          if (err.message === 'SSE_STREAM_END') {
            setStreaming(false)
            isSendMessageRef.current = false
            if (messageStreamCleanupRef.current) {
              messageStreamCleanupRef.current()
              messageStreamCleanupRef.current = null
            }
            // waiting状态不启动空流: ask_user等待用户回复时SSE关闭是正常行为。
            // sessionStatusRef已由appendEvent(wait)同步为'waiting',此处读取判断。
            if (sessionStatusRef.current !== 'waiting') {
              startEmptyStream()
            }
            return
          }
          // 实际错误
          setError(err instanceof Error ? err : new Error(translate(resolveClientLocale(), 'sessions.streamError')))
          setStreaming(false)
          isSendMessageRef.current = false
          setSession((prev) => prev ? { ...prev, status: 'completed' } : null)
          if (messageStreamCleanupRef.current) {
            messageStreamCleanupRef.current()
            messageStreamCleanupRef.current = null
          }
          startEmptyStream()
        },
        // P5.1: SSE comment帧(ping)重置60s无事件超时计时器
        // ping帧每15秒由EventSourceResponse自动发送,表示连接活跃。
        // 收到ping时重置计时器,避免正常长任务误触发60s超时refresh。
        resetNoEventTimer
      )
      // 将消息流的 cleanup 存到独立的 ref，不与 emptyStream 混淆
      messageStreamCleanupRef.current = messageStreamCleanup
    },
    [sessionId, appendEvent, startEmptyStream, stopEmptyStream]
  )

  const stopSession = useCallback(async () => {
    if (!sessionId) return
    // 设置停止标记: 阻止空流在refresh完成前误启动
    stopRequestedRef.current = true
    // 停止所有SSE连接
    stopEmptyStream()
    if (messageStreamCleanupRef.current) {
      messageStreamCleanupRef.current()
      messageStreamCleanupRef.current = null
    }
    isSendMessageRef.current = false
    setStreaming(false)
    try {
      await sessionApi.stopSession(sessionId)
      // 立即更新前端状态为completed,不等refresh
      sessionStatusRef.current = 'completed'
      setSession((prev) => prev ? { ...prev, status: 'completed' } : null)
    } finally {
      // refresh获取最新状态后清除停止标记
      await refresh()
      stopRequestedRef.current = false
    }
  }, [sessionId, stopEmptyStream, refresh])

  return {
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
  }
}
