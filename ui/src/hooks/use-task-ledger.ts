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
import { toast } from 'sonner'

import { ApiError, taskLedgerApi, type TaskLedgerData } from '@/lib/api'
import { resolveClientLocale } from '@/i18n/client'
import { translate } from '@/i18n/translate'

/**
 * 任务账本共享订阅 hook
 *
 * 三个视图(任务总览 / 助理控制台 / 悬浮窗)共用同一份"拉取 + 轮询 + 状态"实现:
 * - 同一查询参数(recent/artifacts)只保留一个 store、一个定时器、一条在途请求,
 *   `/assistant` 页的悬浮窗与控制台不再各跑一份 10s 轮询
 * - 页面不可见时不发请求, 回到前台立即补一次
 * - 无未结束任务且订阅方不要求空轮询时自动停表(避免无意义请求)
 */

export interface TaskLedgerState {
  data: TaskLedgerData | null
  loading: boolean
  refreshing: boolean
  /** 账本开关关闭(接口 404) */
  disabled: boolean
}

export interface UseTaskLedgerOptions {
  recent?: number
  artifacts?: number
  /** 条件订阅: 为 false 时不发请求(如悬浮窗折叠态) */
  enabled?: boolean
  /** 自动刷新间隔(ms) */
  intervalMs?: number
  /** 空轮询: 无进行中任务时仍定时刷新(悬浮窗需要感知"刚完成") */
  pollWhenIdle?: boolean
  /** 首次/手动刷新失败时的提示文案 */
  errorMessage?: string
}

const EMPTY_STATE: TaskLedgerState = {
  data: null,
  loading: true,
  refreshing: false,
  disabled: false,
}

type FetchMode = 'init' | 'silent' | 'manual'

interface LedgerStore {
  key: string
  recent: number
  artifacts: number
  intervalMs: number
  errorMessage: string
  state: TaskLedgerState
  listeners: Set<(state: TaskLedgerState) => void>
  /** 订阅者数量(卸载到 0 时停表并移除可见性监听) */
  refs: number
  /** 要求"无进行中任务也轮询"的订阅者数量 */
  idlePollers: number
  timer: number | null
  inFlight: Promise<void> | null
  onVisibilityChange: () => void
}

const stores = new Map<string, LedgerStore>()

function storeKey(recent: number, artifacts: number): string {
  return `${recent}:${artifacts}`
}

function isDocumentVisible(): boolean {
  return typeof document === 'undefined' || document.visibilityState !== 'hidden'
}

function hasActiveWork(store: LedgerStore): boolean {
  return Boolean(store.state.data && store.state.data.counts.active > 0)
}

function stopTimer(store: LedgerStore): void {
  if (store.timer === null) return
  window.clearInterval(store.timer)
  store.timer = null
}

/** 仅在"有订阅者 + (有进行中任务 或 订阅方要求空轮询)"时保留一个定时器 */
function syncTimer(store: LedgerStore): void {
  const shouldPoll = store.refs > 0 && (hasActiveWork(store) || store.idlePollers > 0)
  if (!shouldPoll) {
    stopTimer(store)
    return
  }
  if (store.timer !== null) return
  store.timer = window.setInterval(() => {
    // 标签页不可见时不发无效请求; 回到前台由 visibilitychange 立即补一次
    if (!isDocumentVisible()) return
    if (!hasActiveWork(store) && store.idlePollers === 0) {
      syncTimer(store)
      return
    }
    void loadLedger(store, 'silent')
  }, store.intervalMs)
}

function patchState(store: LedgerStore, next: Partial<TaskLedgerState>): void {
  store.state = { ...store.state, ...next }
  store.listeners.forEach((listener) => listener(store.state))
  syncTimer(store)
}

/** 同签名同一时刻只允许一条在途请求, 重复调用复用同一 Promise */
function loadLedger(store: LedgerStore, mode: FetchMode): Promise<void> {
  if (store.inFlight) return store.inFlight
  if (mode !== 'silent') patchState(store, { refreshing: true })
  const task = (async () => {
    try {
      const data = await taskLedgerApi.getLedger({ recent: store.recent, artifacts: store.artifacts })
      patchState(store, { data, disabled: false, loading: false, refreshing: false })
    } catch (error) {
      if (error instanceof ApiError && error.code === 404) {
        patchState(store, { disabled: true, loading: false, refreshing: false })
      } else {
        patchState(store, { loading: false, refreshing: false })
        if (mode !== 'silent') {
          toast.error(error instanceof Error ? error.message : store.errorMessage)
        }
      }
    } finally {
      store.inFlight = null
    }
  })()
  store.inFlight = task
  return task
}

function getStore(options: Required<Pick<UseTaskLedgerOptions, 'recent' | 'artifacts' | 'intervalMs' | 'errorMessage'>>): LedgerStore {
  const { recent, artifacts, intervalMs, errorMessage } = options
  const key = storeKey(recent, artifacts)
  const existing = stores.get(key)
  if (existing) {
    existing.intervalMs = intervalMs
    existing.errorMessage = errorMessage
    return existing
  }
  const store: LedgerStore = {
    key,
    recent,
    artifacts,
    intervalMs,
    errorMessage,
    state: EMPTY_STATE,
    listeners: new Set(),
    refs: 0,
    idlePollers: 0,
    timer: null,
    inFlight: null,
    onVisibilityChange: () => undefined,
  }
  store.onVisibilityChange = () => {
    if (!isDocumentVisible() || store.refs === 0) return
    void loadLedger(store, 'silent')
    syncTimer(store)
  }
  stores.set(key, store)
  return store
}

export function useTaskLedger(options: UseTaskLedgerOptions = {}) {
  const {
    recent = 20,
    artifacts = 1,
    enabled = true,
    intervalMs = 10_000,
    pollWhenIdle = false,
    errorMessage = translate(resolveClientLocale(), 'lib.taskLedger.loadFailed'),
  } = options

  const [state, setState] = useState<TaskLedgerState>(EMPTY_STATE)
  const storeRef = useRef<LedgerStore | null>(null)

  useEffect(() => {
    if (!enabled) return undefined
    const store = getStore({ recent, artifacts, intervalMs, errorMessage })
    storeRef.current = store
    const listener = (snapshot: TaskLedgerState) => setState(snapshot)
    store.listeners.add(listener)
    store.refs += 1
    if (pollWhenIdle) store.idlePollers += 1
    if (store.refs === 1) {
      document.addEventListener('visibilitychange', store.onVisibilityChange)
    }
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 订阅共享账本快照(数据由异步请求推送)
    setState(store.state)
    // 挂载即补一次: 离开页面期间账本可能已变化, 缓存不能直接当最新
    void loadLedger(store, store.state.data ? 'silent' : 'init')
    syncTimer(store)

    return () => {
      store.listeners.delete(listener)
      store.refs = Math.max(0, store.refs - 1)
      if (pollWhenIdle) store.idlePollers = Math.max(0, store.idlePollers - 1)
      if (store.refs === 0) {
        document.removeEventListener('visibilitychange', store.onVisibilityChange)
        stopTimer(store)
        // 最后一个订阅者离开即销毁: 不跨页面复用旧快照, 下次进入重新拉取
        if (stores.get(store.key) === store) stores.delete(store.key)
      } else {
        syncTimer(store)
      }
      if (storeRef.current === store) storeRef.current = null
    }
  }, [enabled, recent, artifacts, intervalMs, pollWhenIdle, errorMessage])

  const refresh = useCallback(() => {
    const store = storeRef.current
    if (!store) return Promise.resolve()
    return loadLedger(store, 'manual')
  }, [])

  return { ...state, refresh }
}
