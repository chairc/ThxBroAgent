/**
 * 聊天模型选择的本地记忆
 *
 * 选择按会话记忆在 localStorage: 同一会话后续轮次沿用上次选择,
 * 会话流转(刷新/切换)不丢; 存储失败(隐私模式/配额)只失去记忆, 不影响发送。
 */

const STORAGE_PREFIX = 'thxbro:chat-model:'

/** 模型目录变更事件: 增删改/启停/设默认后通知聊天选择器立即刷新 */
export const MODEL_CATALOG_CHANGED_EVENT = 'app:model-catalog-changed'

/** 广播模型目录变更(无 window 环境静默跳过) */
export function notifyModelCatalogChanged(): void {
  if (typeof window === 'undefined') return
  window.dispatchEvent(new Event(MODEL_CATALOG_CHANGED_EVENT))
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
