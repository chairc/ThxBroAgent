import { useSyncExternalStore } from 'react'
import {
  getChatFlowPrefs,
  setChatFlowPrefs,
  subscribeChatFlowPrefs,
  type ChatFlowPrefs,
} from '@/lib/ui/chat-flow-prefs'

/**
 * 订阅对话流本机偏好
 *
 * 首帧(服务端与水合首帧)返回默认偏好, 首次订阅后切换为本地存储中的值,
 * 保证服务端与客户端首屏一致。
 *
 * Returns:
 *   `[当前偏好, 更新偏好]`; 更新函数为模块级稳定引用
 */
export function useChatFlowPrefs(): [ChatFlowPrefs, (patch: Partial<ChatFlowPrefs>) => void] {
  const prefs = useSyncExternalStore(
    subscribeChatFlowPrefs,
    getChatFlowPrefs,
    getChatFlowPrefs,
  )
  return [prefs, setChatFlowPrefs]
}
