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
 * 会话详情展示状态纯函数
 *
 * 收敛标题回落、会话状态判定、自动跟随与执行中轮次计算,
 * 供会话详情主视图复用并独立断言。
 */
import type { SessionStatus } from '@/lib/api/types'

/** 会话创建/未命名时的占位标题: 详情仍为此值时允许用全局列表标题补位 */
const PLACEHOLDER_SESSION_TITLES = new Set(['', '新对话', '未命名任务', '未命名会话'])

/**
 * 解析标题栏展示标题
 *
 * 详情标题仍为创建占位时用全局会话列表标题补位; 否则保持详情标题。
 *
 * Args:
 *   sessionTitle: 会话详情返回的标题
 *   globalTitle: 全局会话列表中的标题
 *
 * Returns:
 *   标题栏展示标题
 */
export function resolveSessionDisplayTitle(sessionTitle?: string, globalTitle?: string): string {
  const detailTitle = (sessionTitle || '').trim()
  if (PLACEHOLDER_SESSION_TITLES.has(detailTitle)) {
    return globalTitle || sessionTitle || ''
  }
  return sessionTitle || ''
}

/**
 * 会话是否处于活跃态(执行中或等待用户输入)
 *
 * Args:
 *   status: 会话状态
 *
 * Returns:
 *   是否活跃
 */
export function isSessionActiveStatus(status?: SessionStatus): boolean {
  return status === 'running' || status === 'waiting'
}

/**
 * 会话是否仍在推进(待执行、执行中或等待用户输入)
 *
 * Args:
 *   status: 会话状态
 *
 * Returns:
 *   是否仍在推进
 */
export function isSessionAdvancingStatus(status?: SessionStatus): boolean {
  return status === 'running' || status === 'waiting' || status === 'pending'
}

/**
 * 会话本轮是否未结束(执行中或待执行)
 *
 * Args:
 *   status: 会话状态
 *
 * Returns:
 *   本轮是否未结束
 */
export function isSessionRunningStatus(status?: SessionStatus): boolean {
  return status === 'running' || status === 'pending'
}

/**
 * 内容高度变化时是否自动跟随底部
 *
 * Args:
 *   streaming: 是否仍在流式接收事件
 *   status: 会话状态
 *
 * Returns:
 *   是否自动跟随到底部
 */
export function shouldAutoFollowSession(streaming: boolean, status?: SessionStatus): boolean {
  return streaming || isSessionRunningStatus(status)
}

/**
 * 解析执行中轮次下标
 *
 * Args:
 *   status: 会话状态
 *   roundCount: 时间线轮次总数
 *
 * Returns:
 *   执行中轮次下标; 非执行中或无轮次时为 -1
 */
export function resolveActiveRoundIndex(status: SessionStatus | undefined, roundCount: number): number {
  return isSessionRunningStatus(status) ? roundCount - 1 : -1
}
