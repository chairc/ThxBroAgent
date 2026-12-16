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

import type { SSEEventData, ChatMessage, ToolEvent } from '@/lib/api/types'
import type { BotGroupMember } from '@/lib/api/bots'
import { resolveClientLocale } from '@/i18n/client'
import { translate } from '@/i18n/translate'

/** 单个群成员在本轮的状态 */
export type GroupMemberRunStatus =
  | 'idle'
  | 'running'
  | 'completed'
  | 'failed'
  | 'unfinished'

export interface GroupMemberRun {
  botId: string
  name: string
  slug: string
  role: string
  status: GroupMemberRunStatus
  /** 为什么会触发这个 Bot（你 @ 了它 / 协调者分派 / 本轮未参与） */
  reason: string
  /** 失败原因（status=failed 时优先展示） */
  error?: string
}

export interface GroupCollaboration {
  members: GroupMemberRun[]
  /** 已分派但尚未返回的成员 */
  pending: GroupMemberRun[]
  failed: GroupMemberRun[]
  /** 会话仍在执行，且存在已分派但未返回的 Bot */
  waiting: boolean
  /** 一句话摘要（面板标题） */
  summary: string
}

function isMessageEvent(ev: SSEEventData): ev is SSEEventData & { data: ChatMessage } {
  return ev.type === 'message'
}

function isToolEvent(ev: SSEEventData): ev is SSEEventData & { data: ToolEvent } {
  return ev.type === 'tool'
}

function finalStatusOf(msg: ChatMessage): GroupMemberRunStatus | null {
  if (msg.role !== 'assistant') return null
  if (msg.bot_status === 'failed' || msg.bot_error) return 'failed'
  if (msg.bot_status === 'completed') return 'completed'
  if (msg.is_final && !msg.is_thinking) return 'completed'
  return null
}

/** 从 delegate_workers 的工具参数中提取被分派的成员标识（slug 或 bot_id） */
function dispatchedTargets(tool: ToolEvent): string[] {
  if (tool.function !== 'delegate_workers') return []
  const tasks = tool.args?.tasks
  if (!Array.isArray(tasks)) return []
  const out: string[] = []
  for (const task of tasks) {
    if (!task || typeof task !== 'object') continue
    const record = task as Record<string, unknown>
    const target = record.role ?? record.bot_slug ?? record.bot_id ?? record.botId
    if (typeof target === 'string' && target.trim()) out.push(target.trim())
  }
  return out
}

function mentionTargets(text: string): string[] {
  const out: string[] = []
  const regex = /@([^\s@，。,.!?！？:：]+)/g
  let matched = regex.exec(text)
  while (matched) {
    out.push(matched[1])
    matched = regex.exec(text)
  }
  return out
}

/**
 * U8 群 Bot 协作可见
 *
 * 纯前端派生：只用既有 SSE 事件（用户消息 / delegate_workers 工具调用 / 成员消息），
 * 不新增后端事件类型，也不改动任务执行器。
 *
 * 判定顺序（后者覆盖前者）：
 * 1. 本轮未被分派 → idle
 * 2. delegate_workers 的 tasks[].role 命中成员 → running（协调者已分派、尚未返回）
 * 3. 成员消息带 bot_status=completed/failed → completed / failed（失败带 reason）
 * 4. 会话已结束但成员仍停在 running → unfinished（如实标"未返回"，不编造成功/失败）
 */
export function buildGroupCollaboration(
  events: SSEEventData[],
  members: BotGroupMember[],
  running: boolean,
): GroupCollaboration {
  // 只看最近一轮用户消息之后的事件，避免历史轮次的状态串到当前轮
  let start = -1
  for (let i = events.length - 1; i >= 0; i -= 1) {
    const ev = events[i]
    if (isMessageEvent(ev) && ev.data.role === 'user') {
      start = i
      break
    }
  }
  const turn = start >= 0 ? events.slice(start + 1) : events
  const startEvent = start >= 0 ? events[start] : null
  const userText = startEvent && isMessageEvent(startEvent) ? startEvent.data.message : ''

  const bySlug = new Map<string, BotGroupMember>()
  const byId = new Map<string, BotGroupMember>()
  const byName = new Map<string, BotGroupMember>()
  for (const member of members) {
    bySlug.set(member.slug, member)
    byId.set(member.bot_id, member)
    byName.set(member.name, member)
  }

  const dispatched = new Set<string>()
  for (const ev of turn) {
    if (!isToolEvent(ev)) continue
    for (const target of dispatchedTargets(ev.data)) {
      const member = bySlug.get(target) ?? byName.get(target) ?? byId.get(target)
      if (member) dispatched.add(member.bot_id)
      else dispatched.add(target)
    }
  }

  const mentionTokens = mentionTargets(userText)
  const mentioned = new Set<string>()
  for (const member of members) {
    if (mentionTokens.includes(member.name) || mentionTokens.includes(member.slug)) {
      mentioned.add(member.bot_id)
    }
  }

  const results = new Map<string, { status: GroupMemberRunStatus; error?: string }>()
  for (const ev of turn) {
    if (!isMessageEvent(ev)) continue
    const msg = ev.data
    if (!msg.bot_id) continue
    const status = finalStatusOf(msg)
    if (!status) continue
    results.set(msg.bot_id, { status, error: msg.bot_error ?? undefined })
  }

  const locale = resolveClientLocale()
  const rows: GroupMemberRun[] = members.map((member) => {
    const result = results.get(member.bot_id)
    const isDispatched = dispatched.has(member.bot_id)
    const isMentioned = mentioned.has(member.bot_id)
    if (result) {
      return {
        botId: member.bot_id,
        name: member.name,
        slug: member.slug,
        role: member.role,
        status: result.status,
        reason: isMentioned
          ? translate(locale, 'lib.group.reason.mentioned')
          : isDispatched
            ? translate(locale, 'lib.group.reason.dispatched')
            : translate(locale, 'lib.group.reason.replied'),
        error: result.error,
      }
    }
    if (isDispatched) {
      return {
        botId: member.bot_id,
        name: member.name,
        slug: member.slug,
        role: member.role,
        status: running ? 'running' : 'unfinished',
        reason: translate(locale, 'lib.group.reason.dispatchedPending'),
        error: running ? undefined : translate(locale, 'lib.group.error.unfinished'),
      }
    }
    return {
      botId: member.bot_id,
      name: member.name,
      slug: member.slug,
      role: member.role,
      status: 'idle',
      reason: isMentioned
        ? translate(locale, 'lib.group.reason.mentionedNoResult')
        : translate(locale, 'lib.group.reason.idle'),
    }
  })

  const pending = rows.filter((row) => row.status === 'running')
  const failed = rows.filter((row) => row.status === 'failed')
  const unfinished = rows.filter((row) => row.status === 'unfinished')

  let summary = translate(locale, 'lib.group.summary.done')
  if (running && pending.length > 0) {
    summary = translate(locale, 'lib.group.summary.pending', { count: pending.length })
  } else if (failed.length > 0) {
    summary = translate(locale, 'lib.group.summary.failed', { count: failed.length })
  } else if (unfinished.length > 0) {
    summary = translate(locale, 'lib.group.summary.unfinished', { count: unfinished.length })
  } else if (running && rows.every((row) => row.status === 'idle')) {
    summary = translate(locale, 'lib.group.summary.noDispatch')
  }

  return {
    members: rows,
    pending,
    failed,
    waiting: running && pending.length > 0,
    summary,
  }
}
