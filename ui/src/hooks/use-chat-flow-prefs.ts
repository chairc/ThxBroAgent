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
