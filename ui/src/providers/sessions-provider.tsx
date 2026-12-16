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

import React, {createContext, useCallback, useContext, useEffect, useRef, useState, useSyncExternalStore} from 'react'
import {usePathname, useRouter} from 'next/navigation'
import {toast} from 'sonner'
import {sessionApi, ApiError} from '@/lib/api'
import type {Session} from '@/lib/api'
import {
  addUnseenSessionIds,
  clearUnseenSessionId,
  detectCompletedSessions,
  getUnseenSessionIdsServerSnapshot,
  getUnseenSessionIdsSnapshot,
  subscribeUnseenSessionIds,
} from '@/lib/session/session-completion'
import {notifySessionEnd} from '@/lib/ui/web-notify'
import {useUiFeatures} from '@/hooks/use-ui-features'
import {useAuth} from '@/providers/auth-provider'
import {resolveClientLocale} from '@/i18n/client'
import {translate} from '@/i18n/translate'

/** 重连配置 */
const RETRY_CONFIG = {
  maxRetries: 10,
  baseDelay: 1000,
  maxDelay: 30_000,
} as const

/**
 * 从 API 返回值中安全提取 Session 数组
 * 兼容 data 为 { sessions: [...] } / 直接数组 / null 等格式
 */
function normalizeSessions(raw: unknown): Session[] {
  if (Array.isArray(raw)) return raw as Session[]
  if (raw && typeof raw === 'object' && 'sessions' in raw) {
    return Array.isArray((raw as Record<string, unknown>).sessions)
      ? ((raw as Record<string, unknown>).sessions as Session[])
      : []
  }
  return []
}

// ==================== Context ====================

type SessionsContextValue = {
  sessions: Session[]
  loading: boolean
  error: string | null
  /** 手动刷新（通过 REST 接口拉取一次） */
  refresh: () => Promise<void>
  /**
   * 乐观插入会话(置顶): 创建请求返回后立即让新会话出现在侧边栏,
   * 不等待 REST/SSE 对账; 服务器列表包含该会话后自动结束乐观保持
   */
  prependSession: (session: Session) => void
  deleteSession: (sessionId: string) => Promise<boolean>
  /** 修改会话标题(成功后本地列表同步更新, 无需等 SSE 推送) */
  renameSession: (sessionId: string, title: string) => Promise<boolean>
  /** 批量删除自动化任务关联会话(定时任务合并条目删除) */
  deleteSessionsByTaskId: (automationTaskId: string) => Promise<boolean>
  /** 「已完成但未查看」的会话 id(左栏圆点), 进入会话后自动清除 */
  unseenSessionIds: string[]
}

const SessionsContext = createContext<SessionsContextValue | null>(null)

// ==================== Provider ====================

/**
 * 会话列表数据 Provider
 *
 * 放置在 root layout 中，确保不会因为侧边栏展开/折叠而重新挂载。
 *
 * 数据流:
 *  1. 挂载后立即通过 REST GET /sessions 获取初始数据（仅一次）
 *  2. 同时建立 SSE POST /sessions/stream 长连接，接收实时推送
 *  3. SSE 断开后自动指数退避重连
 *  4. refresh() 可手动通过 REST 拉取
 */
export function SessionsProvider({children}: { children: React.ReactNode }) {
  const [sessions, setSessions] = useState<Session[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  /** 「已完成但未查看」集合: 服务端不提供该信号, 由前端在完成回调时记账 */
  const unseenSessionIds = useSyncExternalStore(
    subscribeUnseenSessionIds,
    getUnseenSessionIdsSnapshot,
    getUnseenSessionIdsServerSnapshot,
  )

  const cleanupRef = useRef<(() => void) | null>(null)
  const retryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  /** 确保 REST 初始请求只发起一次（防止 Strict Mode 重复） */
  const initialFetchedRef = useRef(false)
  /** 标记 SSE 是否已经推送过数据，防止 REST 回调覆盖更新的 SSE 数据 */
  const sseReceivedRef = useRef(false)
  /** 乐观插入的会话ID集合: 服务器列表尚未包含它们前,REST/SSE整表替换时保持不被冲掉 */
  const optimisticIdsRef = useRef<Set<string>>(new Set())

  const uiFeatures = useUiFeatures()
  const {can} = useAuth()
  // 前台任务权限: 无读码不请求会话列表与 SSE, 无写码拒绝本地写操作
  const canReadTask = can('asset.task.read')
  const canWriteTask = can('asset.task.write')
  const pathname = usePathname()
  const router = useRouter()
  /** SSE 回调只创建一次, 用 ref 读取最新开关/路由, 避免开关到达后重建长连接 */
  const notifyEnabledRef = useRef(uiFeatures.background_completion_notify)
  const pathnameRef = useRef(pathname)
  const routerRef = useRef(router)
  /** ref 同步放在 effect 中(渲染期写 ref 不安全); 本 effect 必须排在使用方之前 */
  useEffect(() => {
    notifyEnabledRef.current = uiFeatures.background_completion_notify
    pathnameRef.current = pathname
    routerRef.current = router
  })
  /** 上一份服务器列表: 用于「执行中 → 完成」的差分, 首份为空时不补发历史 */
  const prevSessionsRef = useRef<Session[]>([])

  /**
   * 后台完成主动回报: 正在看的会话由页面内通知负责, 这里只处理其他会话。
   * 单次推送最多提示 3 条(批量任务同时完成不刷屏), 其余仅留左栏未读标记。
   */
  const notifyCompleted = useCallback((next: Session[]) => {
    const prev = prevSessionsRef.current
    prevSessionsRef.current = next
    if (!notifyEnabledRef.current) return
    const activeId = /\/sessions\/([^/?#]+)/.exec(pathnameRef.current || '')?.[1]
    const done = detectCompletedSessions(prev, next, activeId)
    if (done.length === 0) return
    // 先记账再提示: 即使 toast 因组件卸载错过, 左栏圆点依然保留
    addUnseenSessionIds(done.map((s) => s.session_id))
    done.slice(0, 3).forEach((session) => {
      const locale = resolveClientLocale()
      const title = session.title || translate(locale, 'sessions.notify.untitled')
      notifySessionEnd('done', title)
      toast.success(translate(locale, 'sessions.notify.completedInline', { title }), {
        action: {
          label: translate(locale, 'sessions.notify.view'),
          onClick: () => routerRef.current.push(`/sessions/${session.session_id}`),
        },
      })
    })
  }, [])

  /** 进入某个会话即视为已查看: 清除其未查看标记, 左栏圆点随之消失 */
  useEffect(() => {
    const openedId = /\/sessions\/([^/?#]+)/.exec(pathname || '')?.[1]
    if (!openedId) return
    clearUnseenSessionId(openedId)
  }, [pathname])

  /**
   * 以服务器列表为准更新会话,同时保留尚未被服务器包含的乐观条目。
   *
   * 乐观条目一旦出现在服务器列表中即从乐观集合移除(对账完成),
   * 之后该会话完全由服务器数据驱动(状态/标题实时更新)。
   */
  const setSessionsFromServer = useCallback((serverSessions: Session[]) => {
    notifyCompleted(serverSessions)
    setSessions((prev) => {
      const serverIds = new Set(serverSessions.map((s) => s.session_id))
      // 对账: 服务器已包含的乐观ID移出集合
      for (const id of optimisticIdsRef.current) {
        if (serverIds.has(id)) optimisticIdsRef.current.delete(id)
      }
      if (optimisticIdsRef.current.size === 0) return serverSessions
      // 保留仍缺的乐观条目(置顶),避免创建后被旧快照冲掉
      const missingOptimistic = prev.filter(
        (s) => optimisticIdsRef.current.has(s.session_id) && !serverIds.has(s.session_id)
      )
      return [...missingOptimistic, ...serverSessions]
    })
  }, [notifyCompleted])

  // ---------- 乐观插入(创建即显示) ----------
  const prependSession = useCallback((session: Session) => {
    optimisticIdsRef.current.add(session.session_id)
    setSessions((prev) => {
      if (prev.some((s) => s.session_id === session.session_id)) return prev
      return [session, ...prev]
    })
  }, [])

  // ---------- 手动刷新 ----------
  const refresh = useCallback(async () => {
    if (!canReadTask) return
    try {
      setLoading(true)
      setError(null)
      const raw = await sessionApi.getSessions()
      setSessionsFromServer(normalizeSessions(raw))
    } catch (err) {
      console.error('[Sessions] REST fetch failed:', err)
      setError(err instanceof Error ? err.message : translate(resolveClientLocale(), 'sessions.loadListFailed'))
    } finally {
      setLoading(false)
    }
  }, [canReadTask, setSessionsFromServer])

  // ---------- 初始 REST 请求（仅一次） ----------
  useEffect(() => {
    if (!canReadTask) return
    if (initialFetchedRef.current) return
    initialFetchedRef.current = true

    sessionApi
      .getSessions()
      .then((raw) => {
        // 仅在 SSE 尚未推送过数据时更新，防止用旧数据覆盖 SSE 已推送的新数据
        if (!sseReceivedRef.current) {
          setSessionsFromServer(normalizeSessions(raw))
        }
        setLoading(false)
        setError(null)
      })
      .catch((err) => {
        console.error('[Sessions] initial fetch failed:', err)
        setError(err instanceof Error ? err.message : translate(resolveClientLocale(), 'sessions.loadListFailed'))
        setLoading(false)
      })
    // setSessionsFromServer为稳定引用(useCallback空依赖),不触发重复执行
  }, [canReadTask, setSessionsFromServer])

  // ---------- SSE 实时订阅 ----------
  useEffect(() => {
    if (!canReadTask) return undefined
    let mounted = true
    let retryCount = 0

    const connect = () => {
      if (!mounted) return

      // 清理上一次连接
      if (cleanupRef.current) {
        cleanupRef.current()
        cleanupRef.current = null
      }

      const cleanup = sessionApi.streamSessions(
        // onSessions
        (newSessions) => {
          if (!mounted) return
          retryCount = 0
          sseReceivedRef.current = true
          setSessionsFromServer(newSessions)
          setLoading(false)
          setError(null)
        },
        // onError / onEnd
        (err) => {
          if (!mounted) return

          // 401 认证失败不重连，由 401 拦截器处理跳转
          if (err instanceof ApiError && err.code === 401) {
            console.warn('[Sessions] SSE authentication failed, stopping reconnect')
            return
          }

          console.warn('[Sessions] SSE disconnected:', err.message)

          if (retryCount >= RETRY_CONFIG.maxRetries) {
            console.error('[Sessions] max retries exceeded, stopping reconnect')
            return
          }

          const delay = Math.min(
            RETRY_CONFIG.baseDelay * Math.pow(2, retryCount),
            RETRY_CONFIG.maxDelay,
          )
          retryCount++
          console.log(`[Sessions] reconnecting in ${delay}ms (attempt ${retryCount})`)
          retryTimerRef.current = setTimeout(connect, delay)
        },
      )

      cleanupRef.current = cleanup
    }

    connect()

    return () => {
      mounted = false
      if (cleanupRef.current) {
        cleanupRef.current()
        cleanupRef.current = null
      }
      if (retryTimerRef.current) {
        clearTimeout(retryTimerRef.current)
        retryTimerRef.current = null
      }
    }
    // setSessionsFromServer为稳定引用(useCallback空依赖),不触发SSE重连
  }, [canReadTask, setSessionsFromServer])

  // ---------- 删除会话 ----------
  const deleteSession = useCallback(async (sessionId: string): Promise<boolean> => {
    if (!canWriteTask) return false
    try {
      await sessionApi.deleteSession(sessionId)
      setSessions((prev) => prev.filter((s) => s.session_id !== sessionId))
      return true
    } catch {
      return false
    }
  }, [canWriteTask])

  // ---------- 修改会话标题 ----------
  const renameSession = useCallback(async (sessionId: string, title: string): Promise<boolean> => {
    if (!canWriteTask) return false
    try {
      await sessionApi.updateTitle(sessionId, title)
      // 本地同步(后端虽会推 SSE 列表, 但推送有间隔, 乐观更新让侧边栏即时生效)
      setSessions((prev) => prev.map((s) => (s.session_id === sessionId ? {...s, title} : s)))
      return true
    } catch {
      return false
    }
  }, [canWriteTask])

  // ---------- 批量删除自动化任务关联会话 ----------
  const deleteSessionsByTaskId = useCallback(async (automationTaskId: string): Promise<boolean> => {
    if (!canWriteTask) return false
    try {
      await sessionApi.batchDeleteSessions({automation_task_id: automationTaskId})
      setSessions((prev) => prev.filter((s) => s.automation_task_id !== automationTaskId))
      return true
    } catch {
      return false
    }
  }, [canWriteTask])

  return (
    <SessionsContext.Provider value={{
      sessions: canReadTask ? sessions : [],
      loading: canReadTask ? loading : false,
      error: canReadTask ? error : null,
      refresh,
      prependSession,
      deleteSession,
      renameSession,
      deleteSessionsByTaskId,
      unseenSessionIds,
    }}>
      {children}
    </SessionsContext.Provider>
  )
}

// ==================== Hook ====================

/**
 * 获取会话列表数据的 Hook
 *
 * 必须在 <SessionsProvider> 内使用
 */
export function useSessions(): SessionsContextValue {
  const ctx = useContext(SessionsContext)
  if (!ctx) {
    throw new Error('useSessions 必须在 SessionsProvider 内使用')
  }
  return ctx
}

