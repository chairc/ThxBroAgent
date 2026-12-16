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
 * 聊天模型选择的本地记忆
 *
 * 选择按会话记忆在 localStorage: 同一会话后续轮次沿用上次选择,
 * 会话流转(刷新/切换)不丢; 存储失败(隐私模式/配额)只失去记忆, 不影响发送。
 */

const STORAGE_PREFIX = 'thxbro:chat-model:'
const FAVORITES_STORAGE_KEY = 'thxbro:model-favorites'

/** 模型目录变更事件: 增删改/启停/设默认后通知聊天选择器立即刷新 */
export const MODEL_CATALOG_CHANGED_EVENT = 'app:model-catalog-changed'

/** 收藏变更事件: 设置页星标切换后通知聊天选择器重新分组 */
export const MODEL_FAVORITES_CHANGED_EVENT = 'app:model-favorites-changed'

/** 广播模型目录变更(无 window 环境静默跳过) */
export function notifyModelCatalogChanged(): void {
  if (typeof window === 'undefined') return
  window.dispatchEvent(new Event(MODEL_CATALOG_CHANGED_EVENT))
}

/**
 * 读取本机收藏的模型ID
 *
 * Returns:
 *   收藏的模型ID列表; 未收藏或读取失败返回空数组
 */
export function readFavoriteModelIds(): string[] {
  if (typeof window === 'undefined') return []
  try {
    const raw = window.localStorage.getItem(FAVORITES_STORAGE_KEY)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed.filter((item): item is string => typeof item === 'string')
  } catch {
    return []
  }
}

/**
 * 写入本机收藏的模型ID
 *
 * Args:
 *   modelIds: 收藏的模型ID列表(自动去重)
 */
export function writeFavoriteModelIds(modelIds: string[]): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(FAVORITES_STORAGE_KEY, JSON.stringify([...new Set(modelIds)]))
  } catch {
    // 存储不可用: 仅失去收藏记忆
  }
}

/** 会话对应的存储键 */
export function modelSelectionKey(sessionId: string): string {
  return `${STORAGE_PREFIX}${sessionId}`
}

/**
 * 读取会话记住的模型ID
 *
 * Args:
 *   sessionId: 会话ID
 *
 * Returns:
 *   模型ID; 未选择或读取失败返回 null(由后端按默认模型解析)
 */
export function readModelChoice(sessionId: string): string | null {
  if (typeof window === 'undefined') return null
  try {
    const value = window.localStorage.getItem(modelSelectionKey(sessionId))
    return value && value.trim() ? value : null
  } catch {
    return null
  }
}

/**
 * 写入/清除会话的模型选择
 *
 * Args:
 *   sessionId: 会话ID
 *   modelId: 模型ID; 传 null 表示恢复默认(删除键)
 */
export function writeModelChoice(sessionId: string, modelId: string | null): void {
  if (typeof window === 'undefined') return
  try {
    if (modelId) {
      window.localStorage.setItem(modelSelectionKey(sessionId), modelId)
    } else {
      window.localStorage.removeItem(modelSelectionKey(sessionId))
    }
  } catch {
    // 存储不可用: 仅失去跨轮记忆
  }
}
