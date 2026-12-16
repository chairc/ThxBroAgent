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

import type { Session } from '@/lib/api'

/** 视为「执行中」的会话状态：只有从这些状态落到 completed 才算一次后台完成 */
const ACTIVE_STATUSES: ReadonlySet<string> = new Set(['running', 'pending', 'waiting'])

/**
 * 「已完成但未查看」的会话 id 集合
 *
 * 服务端的 unread_message_count 在轮次结束时被清零、也不会为普通会话自增，
 * 因此「后台完成未查看」必须由前端自己记账：完成时写入，进入会话时清除。
 * 存 localStorage 以便刷新后仍然保留标记；超出上限丢弃最旧项，异常静默。
 */
const UNSEEN_STORAGE_KEY = 'session-unseen:v1'
const UNSEEN_MAX_ITEMS = 50

/** 服务端/水合首帧快照: 引用稳定, 与改造前 SSR 首帧空集合一致 */
const EMPTY_UNSEEN: string[] = []
/** 客户端快照缓存: 保证 useSyncExternalStore 每次拿到同一引用 */
let unseenCache: string[] | null = null
const unseenListeners = new Set<() => void>()

function readStorage(): string[] {
  if (typeof window === 'undefined') return []
  try {
    const raw = window.localStorage.getItem(UNSEEN_STORAGE_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.filter((id): id is string => typeof id === 'string') : []
  } catch {
    return []
  }
}

function writeStorage(ids: string[]): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(UNSEEN_STORAGE_KEY, JSON.stringify(ids))
  } catch {
    // 隐私模式/配额不足: 仅本次会话内存态生效
  }
}

function getCache(): string[] {
  if (unseenCache === null) unseenCache = Array.from(new Set(readStorage()))
  return unseenCache
}

/** 写入并通知订阅者, 返回最新集合 */
function commitUnseen(ids: string[]): string[] {
  unseenCache = Array.from(new Set(ids))
  writeStorage(unseenCache)
  for (const listener of unseenListeners) listener()
  return unseenCache
}

/** 订阅未查看集合变化（供 useSyncExternalStore 使用） */
export function subscribeUnseenSessionIds(listener: () => void): () => void {
  unseenListeners.add(listener)
  return () => {
    unseenListeners.delete(listener)
  }
}

/** 客户端快照: 首次读取 localStorage, 之后返回缓存引用 */
export function getUnseenSessionIdsSnapshot(): string[] {
  return getCache()
}

/** 服务端快照: 恒为空集合 */
export function getUnseenSessionIdsServerSnapshot(): string[] {
  return EMPTY_UNSEEN
}

/** 读取当前「已完成但未查看」的会话 id 列表（去重、保序） */
export function readUnseenSessionIds(): string[] {
  return Array.from(new Set(getCache()))
}

/** 追加若干会话 id 到未查看集合（已存在则不动，仅保留最近 MAX 项） */
export function addUnseenSessionIds(ids: string[]): string[] {
  return commitUnseen(Array.from(new Set([...ids, ...getCache()])).slice(0, UNSEEN_MAX_ITEMS))
}

/** 清除单个会话的未查看标记（进入该会话时调用） */
export function clearUnseenSessionId(id: string): string[] {
  const current = getCache()
  // 无该标记时直接返回, 避免每次导航都写盘并触发订阅者重渲染
  if (!current.includes(id)) return current
  return commitUnseen(current.filter((item) => item !== id))
}

/**
 * 找出本次推送中「刚完成」的后台会话
 *
 * 只比较前后两份列表，不引入新轮询；首次加载（prev 为空）返回空，
 * 避免刷新页面把历史完成全部补发一遍。当前正在查看的会话不通知，
 * 因为页面内已有完成态与通知。
 */
export function detectCompletedSessions(
  prev: Session[],
  next: Session[],
  activeSessionId?: string | null,
): Session[] {
  if (prev.length === 0 || next.length === 0) return []
  const prevById = new Map(prev.map((s) => [s.session_id, s]))
  const completed: Session[] = []
  for (const session of next) {
    if (session.session_id === activeSessionId) continue
    const before = prevById.get(session.session_id)
    if (!before) continue
    if (ACTIVE_STATUSES.has(before.status) && session.status === 'completed') {
      completed.push(session)
    }
  }
  return completed
}
