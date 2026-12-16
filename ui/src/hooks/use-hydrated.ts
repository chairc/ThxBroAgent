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

const noopSubscribe = () => () => {}

/**
 * SSR水合标记: 服务端渲染及客户端水合首帧返回false, 水合完成后返回true。
 *
 * 用于守护仅浏览器可用的渲染分支(如Radix Dialog的portal/自动id)。
 * 替代"useEffect + setMounted(true)"模式(react-hooks/set-state-in-effect为
 * error级): 本hook由React在快照切换时调度, 不产生同步setState渲染级联。
 */
export function useHydrated(): boolean {
  return useSyncExternalStore(
    noopSubscribe,
    () => true,
    () => false,
  )
}
