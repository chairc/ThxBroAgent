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

/**
 * 对话流本机偏好
 *
 * 三项偏好(右侧操作面板自动展开 / 运行中发送方式 / 工具明细展示)只存本机
 * `localStorage`, 通过订阅让设置窗口与会话视图共享同一份状态。
 * 首帧返回默认值(= 改动前行为), 首次订阅时才读存储, 避免水合前后不一致。
 */
/** 运行中发送语义: 排队(等上一轮结束) / 立即发送(打断当前轮) */
export type ChatSendMode = 'queue' | 'immediate'

/** 工具明细展示: 简洁(默认 = 改动前行为) / 详细(执行中自动展开) */
export type ChatProcessDisplay = 'compact' | 'detailed'

/** 对话流偏好 */
export type ChatFlowPrefs = {
  /** 执行中是否自动展开右侧「电脑操作」面板(默认开启 = 改动前行为) */
  autoOpenMachinePanel: boolean
  /** 运行中发送语义: 排队 / 立即发送(打断当前轮) */
  sendMode: ChatSendMode
  /** 工具明细展示: 简洁(默认 = 改动前行为) / 详细 */
  processDisplay: ChatProcessDisplay
}

/** 本机存储键(仅浏览器本地, 不参与鉴权) */
export const CHAT_FLOW_PREFS_STORAGE_KEY = 'thxbro.chat-flow-prefs'

/** 默认偏好: 三项均等价于改动前行为 */
export const DEFAULT_CHAT_FLOW_PREFS: ChatFlowPrefs = Object.freeze({
  autoOpenMachinePanel: true,
  sendMode: 'queue',
  processDisplay: 'compact',
})

const SEND_MODES: readonly ChatSendMode[] = ['queue', 'immediate']
const PROCESS_DISPLAYS: readonly ChatProcessDisplay[] = ['compact', 'detailed']

let snapshot: ChatFlowPrefs = DEFAULT_CHAT_FLOW_PREFS
let loaded = false
let storageBound = false
const listeners = new Set<() => void>()

/**
 * 将未知输入归一化为合法偏好
 *
 * 逐字段校验, 非法或缺字段回落到默认值(不做整对象丢弃),
 * 存储被清空 / 被手改成部分字段时仍可用。
 *
 * Args:
 *   raw: 来自 localStorage 的原始值
 *
 * Returns:
 *   归一化后的偏好
 */
export function normalizeChatFlowPrefs(raw: unknown): ChatFlowPrefs {
  const merged: ChatFlowPrefs = { ...DEFAULT_CHAT_FLOW_PREFS }
  if (!raw || typeof raw !== 'object') return merged

  const source = raw as Record<string, unknown>
  if (typeof source.autoOpenMachinePanel === 'boolean') {
    merged.autoOpenMachinePanel = source.autoOpenMachinePanel
  }
  if (SEND_MODES.includes(source.sendMode as ChatSendMode)) {
    merged.sendMode = source.sendMode as ChatSendMode
  }
  if (PROCESS_DISPLAYS.includes(source.processDisplay as ChatProcessDisplay)) {
    merged.processDisplay = source.processDisplay as ChatProcessDisplay
  }
  return merged
}

/** 读取本机偏好; 存储缺失或损坏时回落默认 */
function loadPrefs(): ChatFlowPrefs {
  if (typeof window === 'undefined') return { ...DEFAULT_CHAT_FLOW_PREFS }
  try {
    const raw = window.localStorage.getItem(CHAT_FLOW_PREFS_STORAGE_KEY)
    if (!raw) return { ...DEFAULT_CHAT_FLOW_PREFS }
    return normalizeChatFlowPrefs(JSON.parse(raw))
  } catch {
    return { ...DEFAULT_CHAT_FLOW_PREFS }
  }
}

/** 落盘: 只写与默认不同的项, 便于后续调整默认值时自动生效 */
function persistPrefs(prefs: ChatFlowPrefs): void {
  if (typeof window === 'undefined') return
  const diff: Record<string, unknown> = {}
  if (prefs.autoOpenMachinePanel !== DEFAULT_CHAT_FLOW_PREFS.autoOpenMachinePanel) {
    diff.autoOpenMachinePanel = prefs.autoOpenMachinePanel
  }
  if (prefs.sendMode !== DEFAULT_CHAT_FLOW_PREFS.sendMode) diff.sendMode = prefs.sendMode
  if (prefs.processDisplay !== DEFAULT_CHAT_FLOW_PREFS.processDisplay) {
    diff.processDisplay = prefs.processDisplay
  }
  try {
    window.localStorage.setItem(CHAT_FLOW_PREFS_STORAGE_KEY, JSON.stringify(diff))
  } catch {
    // 隐私模式/配额不足: 不阻塞交互, 仅本次会话内生效
  }
}

function emit(): void {
  for (const listener of listeners) listener()
}

function isSamePrefs(a: ChatFlowPrefs, b: ChatFlowPrefs): boolean {
  return (
    a.autoOpenMachinePanel === b.autoOpenMachinePanel &&
    a.sendMode === b.sendMode &&
    a.processDisplay === b.processDisplay
  )
}

/** 跨标签页同步: 其它标签页改偏好后本页立即生效 */
function handleStorageEvent(event: StorageEvent): void {
  if (event.key !== null && event.key !== CHAT_FLOW_PREFS_STORAGE_KEY) return
  const next = loadPrefs()
  if (isSamePrefs(next, snapshot)) return
  snapshot = next
  emit()
}

/**
 * 订阅偏好变更(供 `useSyncExternalStore` 使用)
 *
 * Args:
 *   listener: 变更回调
 *
 * Returns:
 *   取消订阅函数
 */
export function subscribeChatFlowPrefs(listener: () => void): () => void {
  listeners.add(listener)
  if (!loaded) {
    loaded = true
    const stored = loadPrefs()
    const changed = !isSamePrefs(stored, snapshot)
    snapshot = stored
    if (changed) listener()
  }
  if (!storageBound && typeof window !== 'undefined') {
    storageBound = true
    window.addEventListener('storage', handleStorageEvent)
  }
  return () => {
    listeners.delete(listener)
  }
}

/** 当前偏好快照(首帧为默认值) */
export function getChatFlowPrefs(): ChatFlowPrefs {
  return snapshot
}

/**
 * 更新本机偏好(部分字段)
 *
 * Args:
 *   patch: 需要变更的字段; 其余字段保持当前值
 */
export function setChatFlowPrefs(patch: Partial<ChatFlowPrefs>): void {
  const next = normalizeChatFlowPrefs({ ...snapshot, ...patch })
  if (isSamePrefs(next, snapshot)) return
  snapshot = next
  persistPrefs(next)
  emit()
}
