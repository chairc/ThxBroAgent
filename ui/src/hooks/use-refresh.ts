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

'use client'

import { useCallback, useEffect, useRef, useState } from 'react'

import { withMinDuration } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'

export interface UseRefreshOptions {
  /** 动效开启时刷新反馈的最短展示时长(毫秒), 避免请求过快导致动效一闪而过 */
  minDuration?: number
}

export interface UseRefreshResult {
  /** 是否正在执行手动刷新 */
  refreshing: boolean
  /** 触发一次刷新; 刷新中重复调用会被忽略 */
  refresh: () => Promise<void>
}

/**
 * 可复用的手动刷新方法
 *
 * 统一收口刷新按钮的交互约定:
 * - 刷新中重复点击不会发起第二次请求;
 * - 界面动效开启时保证刷新反馈至少展示 `minDuration`, 避免闪烁;
 * - 界面动效关闭时直接等待请求完成, 不额外延时, 也不产生任何视觉变化。
 *
 * 刷新失败由传入的 action 自行提示, 本 hook 只负责状态收尾。
 *
 * Args:
 *   action: 实际执行数据拉取的异步函数
 *   options: 可选配置, 见 `UseRefreshOptions`
 *
 * Returns:
 *   刷新状态与触发方法, 供按钮与 `RefreshableContent` 共同消费
 */
export function useRefresh(
  action: () => Promise<void>,
  options: UseRefreshOptions = {},
): UseRefreshResult {
  const { minDuration = 500 } = options
  const { enabled: motionEnabled } = useMotion()
  const [refreshing, setRefreshing] = useState(false)
  const refreshingRef = useRef(false)
  const actionRef = useRef(action)

  useEffect(() => {
    actionRef.current = action
  }, [action])

  const refresh = useCallback(async () => {
    if (refreshingRef.current) return
    refreshingRef.current = true
    setRefreshing(true)
    try {
      const task = actionRef.current()
      await (motionEnabled ? withMinDuration(task, minDuration) : task)
    } catch {
      // 错误提示由 action 内部处理, 避免 onClick 中产生未捕获的 Promise 拒绝
    } finally {
      refreshingRef.current = false
      setRefreshing(false)
    }
  }, [minDuration, motionEnabled])

  return { refreshing, refresh }
}
