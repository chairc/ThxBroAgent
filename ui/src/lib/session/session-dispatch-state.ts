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
 * 运行中派活入口的可见性判定(纯函数)
 *
 * 背景: 会话底部曾出现常驻提示条, 在"新会话首屏(pending 且无轮次)"
 * "等待人类输入(waiting)" 以及"任务已结束但 SSE streaming 残留"时误出现,
 * 形成与 TRAE 宝不一致的固定噪声。
 *
 * 判据只依赖会话状态与时间线是否已有真实轮次, 不依赖 streaming:
 * streaming 由 SSE 连接派生, 任务结束后可能短暂滞留, 用它判定会让提示条常驻。
 */

import type { SessionStatus } from '@/lib/api/types'
import type { ChatSendMode } from '@/lib/ui/chat-flow-prefs'

export type DispatchVisibilityInput = {
  /** 会话状态(全局列表与详情接口任一来源) */
  status: SessionStatus | null | undefined
  /** 时间线是否已有真实轮次(新会话首屏为空) */
  timelineHasRound: boolean
  /** 只读模式(超管查看他人会话)不提供派活 */
  readOnly: boolean
}

export type DispatchVisibility = {
  visible: boolean
  /** running=任务确实在跑; pending=已受理未出首事件; null=不展示 */
  reason: 'running' | 'pending' | null
}

/** 仅 running/pending 构成冲突; waiting 是等待人类输入, 不算忙 */
export function deriveDispatchVisibility({
  status,
  timelineHasRound,
  readOnly,
}: DispatchVisibilityInput): DispatchVisibility {
  if (readOnly) return { visible: false, reason: null }
  if (!timelineHasRound) return { visible: false, reason: null }
  if (status === 'running') return { visible: true, reason: 'running' }
  if (status === 'pending') return { visible: true, reason: 'pending' }
  return { visible: false, reason: null }
}

export type SendIntentInput = {
  /** 会话状态(详情接口来源) */
  status: SessionStatus | null | undefined
  /** 本机偏好: 排队 / 立即发送 */
  sendMode: ChatSendMode
}

/**
 * 运行中发送是否需要先打断当前轮(纯函数)
 *
 * 判据与停止按钮同口径: running 与 pending(沙箱准备阶段)都视为本轮未结束,
 * 后者若不打断, 新消息必然被后端判定为忙碌。
 * 排队模式恒不打断, 保持既有入队语义。
 */
export function shouldInterruptBeforeSend({ status, sendMode }: SendIntentInput): boolean {
  if (sendMode !== 'immediate') return false
  return status === 'running' || status === 'pending'
}
