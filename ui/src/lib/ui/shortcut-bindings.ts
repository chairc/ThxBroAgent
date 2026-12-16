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
 * 快捷键自定义绑定的本机存储
 *
 * 每个动作(见 `SHORTCUT_ENTRIES`)对应一个组合键(如 `alt+n`), `null` 表示已解除绑定。
 * 绑定只存本机 `localStorage`, 通过订阅让设置窗口与左侧面板共享同一份状态。
 * 首帧返回默认绑定, 首次订阅时才读存储, 避免水合前后文案不一致。
 */
import { SHORTCUT_ENTRIES } from './shortcuts'

/** 绑定存储键 */
export const SHORTCUT_BINDINGS_STORAGE_KEY = 'thxbro.shortcut-bindings'

/** 动作标识 → 组合键(或 null 表示未绑定) */
export type ShortcutBindings = Record<string, string | null>

/** 默认绑定: 条目声明的 `defaultCombo` 优先, 否则沿用 Alt+动作标识 */
export const DEFAULT_SHORTCUT_BINDINGS: ShortcutBindings = Object.freeze(
  Object.fromEntries(
    SHORTCUT_ENTRIES.map((entry) => [entry.letter, entry.defaultCombo ?? `alt+${entry.letter}`]),
  ),
) as ShortcutBindings

/** 修饰键的分段名与展示文案 */
const MODIFIER_LABELS: Record<string, string> = {
  ctrl: 'Ctrl',
  alt: 'Alt',
  shift: 'Shift',
  meta: 'Meta',
}

/** 特殊键: event.code → 存储用键名 */
const SPECIAL_KEY_CODES: Record<string, string> = {
  Space: 'space',
  Enter: 'enter',
  Backspace: 'backspace',
  Delete: 'delete',
  ArrowUp: 'arrowup',
  ArrowDown: 'arrowdown',
  ArrowLeft: 'arrowleft',
  ArrowRight: 'arrowright',
  Home: 'home',
  End: 'end',
  PageUp: 'pageup',
  PageDown: 'pagedown',
  Comma: ',',
  Period: '.',
  Slash: '/',
  Semicolon: ';',
  Quote: "'",
  BracketLeft: '[',
  BracketRight: ']',
  Minus: '-',
  Equal: '=',
  Backquote: '`',
  Backslash: '\\',
}

/** 特殊键展示文案(字母与数字直接大写输出) */
const SPECIAL_KEY_LABELS: Record<string, string> = {
  space: 'Space',
  enter: 'Enter',
  backspace: 'Backspace',
  delete: 'Delete',
  arrowup: '↑',
  arrowdown: '↓',
  arrowleft: '←',
  arrowright: '→',
  home: 'Home',
  end: 'End',
  pageup: 'PageUp',
  pagedown: 'PageDown',
}

/** 存储不可用时(隐私模式)仍保持内存内生效 */
let snapshot: ShortcutBindings = DEFAULT_SHORTCUT_BINDINGS
let loaded = false
const listeners = new Set<() => void>()

/** 读本地存储并与默认值合并: 缺失项回落默认, null 视为用户主动解绑 */
function loadBindings(): ShortcutBindings {
  const merged: ShortcutBindings = { ...DEFAULT_SHORTCUT_BINDINGS }
  if (typeof window === 'undefined') return merged

  try {
    const raw = window.localStorage.getItem(SHORTCUT_BINDINGS_STORAGE_KEY)
    if (!raw) return merged
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') return merged
    for (const [actionId, combo] of Object.entries(parsed as Record<string, unknown>)) {
      if (!(actionId in merged)) continue
      merged[actionId] = typeof combo === 'string' && combo ? combo : null
    }
  } catch {
    return merged
  }
  return merged
}

/** 落盘: 只写与默认不同的项, 便于后续调整默认绑定时生效 */
function persistBindings(bindings: ShortcutBindings): void {
  if (typeof window === 'undefined') return
  try {
    const diff: Record<string, string | null> = {}
    for (const [actionId, combo] of Object.entries(bindings)) {
      if (combo !== DEFAULT_SHORTCUT_BINDINGS[actionId]) diff[actionId] = combo
    }
    window.localStorage.setItem(SHORTCUT_BINDINGS_STORAGE_KEY, JSON.stringify(diff))
  } catch {
    // 隐私模式/配额不足: 不阻塞交互, 仅本次会话内生效
  }
}

function emit(): void {
  for (const listener of listeners) listener()
}

/**
 * 订阅绑定变更(供 `useSyncExternalStore` 使用)
 *
 * Args:
 *   listener: 变更回调
 *
 * Returns:
 *   取消订阅函数
 */
export function subscribeShortcutBindings(listener: () => void): () => void {
  listeners.add(listener)
  if (!loaded) {
    loaded = true
    const stored = loadBindings()
    const changed = Object.keys(stored).some((actionId) => stored[actionId] !== snapshot[actionId])
    snapshot = stored
    if (changed) listener()
  }
  return () => {
    listeners.delete(listener)
  }
}

/** 当前绑定快照(首帧为默认值) */
export function getShortcutBindings(): ShortcutBindings {
  return snapshot
}

/**
 * 写入单个动作的绑定
 *
 * 与其他动作冲突时清空对方绑定(同一组合键只保留一处), 便于直接"抢占"已占用的键位。
 *
 * Args:
 *   actionId: 动作标识(见 `SHORTCUT_ENTRIES.letter`)
 *   combo: 组合键字符串(如 `ctrl+k`), `null` 表示解除绑定
 */
export function setShortcutBinding(actionId: string, combo: string | null): void {
  const next: ShortcutBindings = { ...snapshot }
  if (combo) {
    for (const [id, value] of Object.entries(next)) {
      if (id !== actionId && value === combo) next[id] = null
    }
  }
  next[actionId] = combo
  snapshot = next
  persistBindings(next)
  emit()
}

/** 恢复全部默认绑定 */
export function resetShortcutBindings(): void {
  snapshot = { ...DEFAULT_SHORTCUT_BINDINGS }
  persistBindings(snapshot)
  emit()
}

/**
 * 组合键展示文案
 *
 * Args:
 *   combo: 组合键字符串, 为空时返回空串
 *
 * Returns:
 *   如 `Ctrl+Alt+K`、`Alt+↑`
 */
export function formatCombo(combo: string | null | undefined): string {
  if (!combo) return ''
  return combo
    .split('+')
    .map((part) => {
      if (MODIFIER_LABELS[part]) return MODIFIER_LABELS[part]
      if (SPECIAL_KEY_LABELS[part]) return SPECIAL_KEY_LABELS[part]
      return part.toUpperCase()
    })
    .join('+')
}

/**
 * 从键盘事件生成组合键字符串
 *
 * 有修饰键(Ctrl/Alt/Shift/Meta)时接受字母、数字、功能键与特殊键;
 * 无修饰键时只接受特殊键(如 Enter), 避免单字母绑定在全局监听里误触。
 * 忽略单独的修饰键按下; Esc 与 Tab 保留给取消录制与焦点切换, 不作为可绑定键。
 * 字母与数字取 `event.code`(macOS 上 Alt+字母的 `event.key` 是特殊字符)。
 *
 * Args:
 *   event: 键盘事件
 *
 * Returns:
 *   组合键字符串; 尚不构成完整组合时返回 null
 */
export function comboFromKeyboardEvent(event: KeyboardEvent): string | null {
  if (event.key === 'Escape' || event.key === 'Tab') return null

  let key: string | null = null
  let bareAllowed = false
  if (/^Key[A-Z]$/.test(event.code)) {
    key = event.code.slice(3).toLowerCase()
  } else if (/^Digit[0-9]$/.test(event.code)) {
    key = event.code.slice(5)
  } else if (/^F([1-9]|1[0-2])$/.test(event.code)) {
    key = event.code.toLowerCase()
  } else if (SPECIAL_KEY_CODES[event.code]) {
    key = SPECIAL_KEY_CODES[event.code]
    bareAllowed = true
  }
  if (!key) return null

  const parts: string[] = []
  if (event.ctrlKey) parts.push('ctrl')
  if (event.altKey) parts.push('alt')
  if (event.shiftKey) parts.push('shift')
  if (event.metaKey) parts.push('meta')
  if (parts.length === 0) return bareAllowed ? key : null

  return [...parts, key].join('+')
}
