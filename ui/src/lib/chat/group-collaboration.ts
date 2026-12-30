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
import type { SupportedLocale } from '@/i18n/config'
import type { MessageKey } from '@/i18n/types'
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

/** 成员标识索引：按 slug / name / bot_id 查回群成员 */
type MemberIndex = {
  bySlug: Map<string, BotGroupMember>
  byId: Map<string, BotGroupMember>
  byName: Map<string, BotGroupMember>
}

/** 单条成员消息的终态结果 */
type MemberResult = {
  status: GroupMemberRunStatus
  error?: string
}

/** 构造单个成员行所需的判定输入 */
type MemberRowState = {
  result?: MemberResult
  dispatched: boolean
  mentioned: boolean
}

/** 汇总摘要所需的计数与轮次状态 */
type GroupSummaryInput = {
  rows: GroupMemberRun[]
  pendingCount: number
  failedCount: number
  unfinishedCount: number
  running: boolean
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
 * 定位最后一轮起点（最后一条用户消息的下标）
 *
 * Args:
 *   events: 会话事件
 *
 * Returns:
 *   最后一条用户消息的下标；不存在时返回 -1
 */
function findLatestUserIndex(events: SSEEventData[]): number {
  for (let i = events.length - 1; i >= 0; i -= 1) {
    const ev = events[i]
    if (isMessageEvent(ev) && ev.data.role === 'user') return i
  }
  return -1
}

/**
 * 切出最近一轮的事件与用户输入
 *
 * Args:
 *   events: 会话事件
 *
 * Returns:
 *   最后一条用户消息之后的事件与本轮用户文本；无用户消息时取全部事件且文本为空
 */
function extractLatestTurn(events: SSEEventData[]): { turn: SSEEventData[]; userText: string } {
  const start = findLatestUserIndex(events)
  if (start < 0) return { turn: events, userText: '' }
  const startEvent = events[start]
  const userText = isMessageEvent(startEvent) ? startEvent.data.message : ''
  return { turn: events.slice(start + 1), userText }
}

/**
 * 为群成员建立 slug / bot_id / name 索引
 *
 * Args:
 *   members: 群成员列表
 *
 * Returns:
 *   三张按不同标识映射到成员的查找表
 */
function buildMemberIndex(members: BotGroupMember[]): MemberIndex {
  const bySlug = new Map<string, BotGroupMember>()
  const byId = new Map<string, BotGroupMember>()
  const byName = new Map<string, BotGroupMember>()
  for (const member of members) {
    bySlug.set(member.slug, member)
    byId.set(member.bot_id, member)
    byName.set(member.name, member)
  }
  return { bySlug, byId, byName }
}

/**
 * 按 slug → name → bot_id 的顺序把分派目标解析为群成员
 *
 * Args:
 *   target: 分派目标标识
 *   index: 成员标识索引
 *
 * Returns:
 *   命中的群成员；未命中时返回 undefined
 */
function matchMember(target: string, index: MemberIndex): BotGroupMember | undefined {
  return index.bySlug.get(target) ?? index.byName.get(target) ?? index.byId.get(target)
}

/**
 * 汇总本轮被分派的成员标识
 *
 * Args:
 *   turn: 本轮事件
 *   index: 成员标识索引
 *
 * Returns:
 *   已分派的 bot_id 集合；未匹配到成员的原始目标也按原样收入
 */
function collectDispatched(index: MemberIndex, turn: SSEEventData[]): Set<string> {
  const dispatched = new Set<string>()
  for (const ev of turn) {
    if (!isToolEvent(ev)) continue
    for (const target of dispatchedTargets(ev.data)) {
      const member = matchMember(target, index)
      dispatched.add(member ? member.bot_id : target)
    }
  }
  return dispatched
}

/**
 * 汇总本轮被 @ 提及的成员标识
 *
 * Args:
 *   members: 群成员列表
 *   userText: 本轮用户输入的文本
 *
 * Returns:
 *   被提及成员的 bot_id 集合
 */
function collectMentioned(members: BotGroupMember[], userText: string): Set<string> {
  const tokens = mentionTargets(userText)
  const mentioned = new Set<string>()
  for (const member of members) {
    if (tokens.includes(member.name) || tokens.includes(member.slug)) {
      mentioned.add(member.bot_id)
    }
  }
  return mentioned
}

/**
 * 汇总本轮成员消息的终态结果（同一成员后者覆盖前者）
 *
 * Args:
 *   turn: 本轮事件
 *
 * Returns:
 *   成员 bot_id 到终态结果的映射
 */
function collectMemberResults(turn: SSEEventData[]): Map<string, MemberResult> {
  const results = new Map<string, MemberResult>()
  for (const ev of turn) {
    if (!isMessageEvent(ev)) continue
    const msg = ev.data
    if (!msg.bot_id) continue
    const status = finalStatusOf(msg)
    if (!status) continue
    results.set(msg.bot_id, { status, error: msg.bot_error ?? undefined })
  }
  return results
}

/** 成员行的公共标识字段 */
function memberIdentity(
  member: BotGroupMember,
): Pick<GroupMemberRun, 'botId' | 'name' | 'slug' | 'role'> {
  return {
    botId: member.bot_id,
    name: member.name,
    slug: member.slug,
    role: member.role,
  }
}

/**
 * 有终态结果时的说明文案 key
 *
 * Args:
 *   state: 成员行判定输入
 *
 * Returns:
 *   说明文案 key，优先级为 @ 提及 > 协调者分派 > 本轮回复
 */
function resultReasonKey(state: MemberRowState): MessageKey {
  if (state.mentioned) return 'lib.group.reason.mentioned'
  if (state.dispatched) return 'lib.group.reason.dispatched'
  return 'lib.group.reason.replied'
}

function buildResultRow(
  member: BotGroupMember,
  result: MemberResult,
  state: MemberRowState,
  locale: SupportedLocale,
): GroupMemberRun {
  return {
    ...memberIdentity(member),
    status: result.status,
    reason: translate(locale, resultReasonKey(state)),
    error: result.error,
  }
}

function buildDispatchedRow(
  member: BotGroupMember,
  running: boolean,
  locale: SupportedLocale,
): GroupMemberRun {
  return {
    ...memberIdentity(member),
    status: running ? 'running' : 'unfinished',
    reason: translate(locale, 'lib.group.reason.dispatchedPending'),
    error: running ? undefined : translate(locale, 'lib.group.error.unfinished'),
  }
}

function buildIdleRow(
  member: BotGroupMember,
  mentioned: boolean,
  locale: SupportedLocale,
): GroupMemberRun {
  return {
    ...memberIdentity(member),
    status: 'idle',
    reason: mentioned
      ? translate(locale, 'lib.group.reason.mentionedNoResult')
      : translate(locale, 'lib.group.reason.idle'),
  }
}

/** 判定顺序：有终态结果 > 已分派未返回 > 本轮未参与 */
function buildMemberRow(
  member: BotGroupMember,
  state: MemberRowState,
  running: boolean,
  locale: SupportedLocale,
): GroupMemberRun {
  if (state.result) return buildResultRow(member, state.result, state, locale)
  if (state.dispatched) return buildDispatchedRow(member, running, locale)
  return buildIdleRow(member, state.mentioned, locale)
}

function isIdleRow(row: GroupMemberRun): boolean {
  return row.status === 'idle'
}

/**
 * 归并面板标题摘要
 *
 * Args:
 *   input: 行数据、各状态计数与轮次执行状态
 *   locale: 当前界面语言
 *
 * Returns:
 *   摘要文案，优先级为未返回（仍在执行）> 失败 > 未返回（已结束）> 未分派 > 已完成
 */
function resolveSummary(input: GroupSummaryInput, locale: SupportedLocale): string {
  if (input.running && input.pendingCount > 0) {
    return translate(locale, 'lib.group.summary.pending', { count: input.pendingCount })
  }
  if (input.failedCount > 0) {
    return translate(locale, 'lib.group.summary.failed', { count: input.failedCount })
  }
  if (input.unfinishedCount > 0) {
    return translate(locale, 'lib.group.summary.unfinished', { count: input.unfinishedCount })
  }
  if (input.running && input.rows.every(isIdleRow)) {
    return translate(locale, 'lib.group.summary.noDispatch')
  }
  return translate(locale, 'lib.group.summary.done')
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
  const { turn, userText } = extractLatestTurn(events)
  const memberIndex = buildMemberIndex(members)
  const dispatched = collectDispatched(memberIndex, turn)
  const mentioned = collectMentioned(members, userText)
  const results = collectMemberResults(turn)
  const locale = resolveClientLocale()

  const rows = members.map((member) =>
    buildMemberRow(
      member,
      {
        result: results.get(member.bot_id),
        dispatched: dispatched.has(member.bot_id),
        mentioned: mentioned.has(member.bot_id),
      },
      running,
      locale,
    ),
  )

  const pending = rows.filter((row) => row.status === 'running')
  const failed = rows.filter((row) => row.status === 'failed')
  const unfinished = rows.filter((row) => row.status === 'unfinished')
  const summary = resolveSummary(
    {
      rows,
      pendingCount: pending.length,
      failedCount: failed.length,
      unfinishedCount: unfinished.length,
      running,
    },
    locale,
  )

  return {
    members: rows,
    pending,
    failed,
    waiting: running && pending.length > 0,
    summary,
  }
}
