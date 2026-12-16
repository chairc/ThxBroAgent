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
  getShortcutBindings,
  subscribeShortcutBindings,
  type ShortcutBindings,
} from '@/lib/ui/shortcut-bindings'

/**
 * 订阅快捷键自定义绑定
 *
 * 首帧(服务端与水合首帧)返回默认绑定, 首次订阅后切换为本地存储中的绑定,
 * 保证服务端与客户端首屏一致。
 *
 * Returns:
 *   动作标识 → 组合键(或 null 表示未绑定)
 */
export function useShortcutBindings(): ShortcutBindings {
  return useSyncExternalStore(
    subscribeShortcutBindings,
    getShortcutBindings,
    getShortcutBindings,
  )
}
