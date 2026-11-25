/**
 * 会话运行状态(纯函数): 与账本 counts、队列位次、来源标签共用同一 status 原值。
 *
 * pending 与 running 都表示"任务在跑"(pending 为已受理未出首事件),
 * waiting 表示等待人类输入——不算忙, 不出现派活条。
 */

import type { SessionStatus } from '@/lib/api/types'

export type SessionRunState = 'running' | 'waiting' | 'done' | 'idle'

export const SESSION_RUN_LABEL: Record<SessionRunState, string> = {
  running: '执行中',
  waiting: '等待你',
  done: '已完成',
  idle: '',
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
const STATUS_META: Record<string, SessionStatusMeta> = {
  running: { label: '执行中', tone: 'active' },
  pending: { label: '准备中', tone: 'pending' },
  waiting: { label: '等待你', tone: 'waiting' },
  completed: { label: '已完成', tone: 'done' },
  failed: { label: '失败', tone: 'failed' },
}

export function resolveSessionStatusMeta(status: string | null | undefined): SessionStatusMeta {
  return STATUS_META[status ?? ''] ?? STATUS_META.pending
}

/** 账本条目: 有失败摘要时优先显示"失败", 否则按 status 映射 */
export function resolveLedgerStatusLabel(status: string | null | undefined, failed = false): string {
  return failed ? STATUS_META.failed.label : resolveSessionStatusMeta(status).label
}
