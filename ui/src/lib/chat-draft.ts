/**
 * 会话草稿（仅本机 localStorage）
 *
 * 只保存「尚未发送」的输入内容：发送成功即刻清除，发送失败保留供重试；
 * 不落库、不上传、不跨设备，读写异常（隐私模式/配额满）静默降级为「无草稿」。
 */

const DRAFT_KEY_PREFIX = 'chat-draft:v1:'

/** 单会话草稿上限：超出截断保留前 N 个字符，避免把 localStorage 写满 */
export const CHAT_DRAFT_MAX_LENGTH = 8000

function draftKey(sessionId?: string | null): string | null {
  const id = sessionId?.trim()
  return id ? `${DRAFT_KEY_PREFIX}${id}` : null
}

/** 读取草稿：无会话 id / 无存储 / 异常时返回 null（调用方按空输入处理） */
export function readChatDraft(sessionId?: string | null): string | null {
  const key = draftKey(sessionId)
  if (!key || typeof window === 'undefined') return null
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

/** 写入草稿：空内容视为清除；超长截断；写入失败静默忽略 */
export function writeChatDraft(sessionId?: string | null, text?: string | null): void {
  const key = draftKey(sessionId)
  if (!key || typeof window === 'undefined') return
  try {
    if (!text) {
      window.localStorage.removeItem(key)
      return
    }
    window.localStorage.setItem(key, text.slice(0, CHAT_DRAFT_MAX_LENGTH))
  } catch {
    // 隐私模式/配额已满：降级为无草稿，不影响输入本身
  }
}

/** 清除草稿（发送成功后调用） */
export function clearChatDraft(sessionId?: string | null): void {
  writeChatDraft(sessionId, '')
}
