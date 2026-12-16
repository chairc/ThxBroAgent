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
 * 会话运行状态(纯函数): 与账本 counts、队列位次、来源标签共用同一 status 原值。
 *
 * pending 与 running 都表示"任务在跑"(pending 为已受理未出首事件),
 * waiting 表示等待人类输入——不算忙, 不出现派活条。
 *
 * 标签经字典渲染(源语言 en-US), 关闭态输出 legacy 中文。
 */

import { resolveClientLocale } from '@/i18n/client'
import { translate } from '@/i18n/translate'
import type { MessageKey } from '@/i18n/types'
import type { SessionStatus } from '@/lib/api/types'

export type SessionRunState = 'running' | 'waiting' | 'done' | 'idle'

/** 运行态标签键(idle 无标签) */
const SESSION_RUN_LABEL_KEYS: Record<SessionRunState, MessageKey | null> = {
  running: 'lib.sessionRun.running',
  waiting: 'lib.sessionRun.waiting',
  done: 'lib.sessionRun.done',
  idle: null,
}

/**
 * 读取运行态展示标签
 *
 * Args:
 *   state: 运行态
 *
 * Returns:
 *   本地化标签; idle 返回空串
 */
export function sessionRunLabel(state: SessionRunState): string {
  const key = SESSION_RUN_LABEL_KEYS[state]
  return key ? translate(resolveClientLocale(), key) : ''
}

export function deriveSessionRunState(status: SessionStatus | null | undefined): SessionRunState {
  if (status === 'running' || status === 'pending') return 'running'
  if (status === 'waiting') return 'waiting'
  if (status === 'completed') return 'done'
  return 'idle'
}

/** 状态语义色: 由徽标/图标统一映射, 具体样式只在 SessionStatusBadge 内定义 */
export type SessionStatusTone = 'active' | 'waiting' | 'pending' | 'done' | 'failed'

export interface SessionStatusMeta {
  label: string
  tone: SessionStatusTone
}

/**
 * 账本三视图共用状态词表(唯一来源)
 *
 * 之前 task-ledger-view / assistant-console-view / assistant-dock 各自维护一份
 * 标签与配色, 出现"已完成/完成/待处理"口径漂移; 收敛到此处后三处只做渲染。
 */
const STATUS_META_KEYS: Record<string, { labelKey: MessageKey; tone: SessionStatusTone }> = {
  running: { labelKey: 'lib.sessionStatus.running', tone: 'active' },
  pending: { labelKey: 'lib.sessionStatus.pending', tone: 'pending' },
  waiting: { labelKey: 'lib.sessionStatus.waiting', tone: 'waiting' },
  completed: { labelKey: 'lib.sessionStatus.completed', tone: 'done' },
  failed: { labelKey: 'lib.sessionStatus.failed', tone: 'failed' },
}

export function resolveSessionStatusMeta(status: string | null | undefined): SessionStatusMeta {
  const meta = STATUS_META_KEYS[status ?? ''] ?? STATUS_META_KEYS.pending
  return { label: translate(resolveClientLocale(), meta.labelKey), tone: meta.tone }
}

/** 账本条目: 有失败摘要时优先显示"失败", 否则按 status 映射 */
export function resolveLedgerStatusLabel(status: string | null | undefined, failed = false): string {
  if (failed) {
    return translate(resolveClientLocale(), 'lib.sessionStatus.failed')
  }
  return resolveSessionStatusMeta(status).label
}
