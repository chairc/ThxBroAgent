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

import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { buildGroupCollaboration } from './group-collaboration'
import type { BotGroupMember } from '@/lib/api/bots'
import type { ChatMessage, SSEEventData, ToolEvent } from '@/lib/api/types'
import { LOCALE_COOKIE } from '@/i18n/config'

function member(overrides: Partial<BotGroupMember> = {}): BotGroupMember {
  return {
    bot_id: 'bot-1',
    slug: 'writer',
    name: 'Writer',
    avatar_url: null,
    bot_version_id: null,
    role: 'member',
    member_status: 'active',
    bot_status: 'active',
    ...overrides,
  }
}

function userMessage(message: string): SSEEventData {
  return { type: 'message', data: { role: 'user', message } }
}

function assistantMessage(data: Partial<ChatMessage> = {}): SSEEventData {
  return {
    type: 'message',
    data: {
      ...data,
      role: data.role ?? 'assistant',
      message: data.message ?? '',
    },
  }
}

function toolCall(fn: string, args: Record<string, unknown> = {}): SSEEventData {
  const data: ToolEvent = { name: fn, function: fn, args }
  return { type: 'tool', data }
}

function delegate(tasks: unknown): SSEEventData {
  return toolCall('delegate_workers', { tasks })
}

const WRITER = member()
const RESEARCHER = member({ bot_id: 'bot-2', slug: 'researcher', name: 'Researcher' })
const REVIEWER = member({ bot_id: 'bot-3', slug: 'reviewer', name: 'Reviewer' })

describe('group-collaboration 轮次切片', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'en-US'
  })

  it('只统计最后一条用户消息之后的事件，历史轮次不串入当前轮', () => {
    const events: SSEEventData[] = [
      userMessage('上一轮'),
      delegate([{ role: 'writer' }]),
      assistantMessage({ bot_id: 'bot-1', bot_status: 'completed' }),
      userMessage('新一轮'),
    ]

    const result = buildGroupCollaboration(events, [WRITER], false)

    expect(result.members).toEqual([
      {
        botId: 'bot-1',
        name: 'Writer',
        slug: 'writer',
        role: 'member',
        status: 'idle',
        reason: 'Not involved this round',
      },
    ])
    expect(result.summary).toBe('Collaboration in this round is complete')
  })

  it('没有任何用户消息时使用全部事件', () => {
    const events: SSEEventData[] = [
      delegate([{ role: 'writer' }]),
      assistantMessage({ bot_id: 'bot-1', bot_status: 'completed' }),
    ]

    const result = buildGroupCollaboration(events, [WRITER], false)

    expect(result.members[0]).toMatchObject({
      status: 'completed',
      reason: 'Dispatched by the coordinator',
    })
  })
})

describe('group-collaboration 状态与旧 payload 降级', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'en-US'
  })

  it('旧 payload 缺 bot_status 时按 is_final 且非 thinking 判 completed', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      assistantMessage({ bot_id: 'bot-1', is_final: true }),
    ]

    const result = buildGroupCollaboration(events, [WRITER], false)

    expect(result.members[0].status).toBe('completed')
  })

  it('is_thinking 与 is_final 同时为真不算终态', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      assistantMessage({ bot_id: 'bot-1', is_final: true, is_thinking: true }),
    ]

    const result = buildGroupCollaboration(events, [WRITER], false)

    expect(result.members[0].status).toBe('idle')
  })

  it('bot_error 无 bot_status 也判 failed 并透传失败原因', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      assistantMessage({ bot_id: 'bot-1', bot_error: '上游超时' }),
    ]

    const result = buildGroupCollaboration(events, [WRITER], false)

    expect(result.members[0]).toMatchObject({ status: 'failed', error: '上游超时' })
    expect(result.failed).toHaveLength(1)
  })

  it('bot_status=failed 优先于 completed 与 is_final', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      assistantMessage({
        bot_id: 'bot-1',
        bot_status: 'failed',
        bot_error: '失败',
        is_final: true,
      }),
    ]

    const result = buildGroupCollaboration(events, [WRITER], false)

    expect(result.members[0]).toMatchObject({ status: 'failed', error: '失败' })
  })

  it('bot_status=completed 优先于 is_thinking', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      assistantMessage({
        bot_id: 'bot-1',
        bot_status: 'completed',
        is_thinking: true,
        is_final: true,
      }),
    ]

    const result = buildGroupCollaboration(events, [WRITER], false)

    expect(result.members[0].status).toBe('completed')
  })

  it('同一成员多条消息以后者终态覆盖前者', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      assistantMessage({ bot_id: 'bot-1', bot_status: 'completed' }),
      assistantMessage({ bot_id: 'bot-1', bot_status: 'failed', bot_error: '后失败' }),
    ]

    const result = buildGroupCollaboration(events, [WRITER], false)

    expect(result.members[0]).toMatchObject({ status: 'failed', error: '后失败' })
  })

  it('缺 bot_id、非 assistant 或缺终态判据的消息不产生结果', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      assistantMessage({ bot_status: 'completed' }),
      assistantMessage({ role: 'user', bot_id: 'bot-1', bot_status: 'completed' }),
      assistantMessage({ bot_id: 'bot-1', is_final: false }),
    ]

    const result = buildGroupCollaboration(events, [WRITER], true)

    expect(result.members[0].status).toBe('idle')
  })
})

describe('group-collaboration 分派目标解析', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'en-US'
  })

  it('delegate_workers 的 role/bot_slug/bot_id/botId 均可命中成员', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      delegate([
        { role: ' writer ' },
        { bot_slug: 'researcher' },
        { bot_id: 'bot-3' },
      ]),
      toolCall('delegate_workers', {
        tasks: [{ botId: 'bot-3' }],
      }),
    ]

    const result = buildGroupCollaboration(events, [WRITER, RESEARCHER, REVIEWER], true)

    expect(result.members.map((row) => row.status)).toEqual(['running', 'running', 'running'])
    expect(result.pending).toHaveLength(3)
  })

  it('可按成员 name 或 bot_id 命中（name 在 slug 之后、bot_id 之前匹配）', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      delegate([{ role: 'Researcher' }, { role: 'bot-3' }]),
    ]

    const result = buildGroupCollaboration(events, [WRITER, RESEARCHER, REVIEWER], true)

    expect(result.members.map((row) => row.status)).toEqual(['idle', 'running', 'running'])
  })

  it('无效 tasks 载荷与空目标被忽略', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      delegate('not-an-array'),
      delegate([null, 'oops', 3, { role: '' }, { bot_id: '   ' }, {}]),
      toolCall('other_tool', { tasks: [{ role: 'writer' }] }),
    ]

    const result = buildGroupCollaboration(events, [WRITER], true)

    expect(result.members[0].status).toBe('idle')
  })

  it('未匹配到成员的分派目标不影响任何成员状态', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      delegate([{ role: 'ghost' }]),
    ]

    const result = buildGroupCollaboration(events, [WRITER], true)

    expect(result.members[0].status).toBe('idle')
    expect(result.summary).toBe('This round has not been dispatched to any bot yet')
  })
})

describe('group-collaboration @ 提及与说明优先级', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'en-US'
  })

  it('@ 名称或 slug 均可命中，标点作为分隔符', () => {
    const events: SSEEventData[] = [
      userMessage('请 @Writer, 和 @researcher：分别处理'),
      assistantMessage({ bot_id: 'bot-1', bot_status: 'completed' }),
      assistantMessage({ bot_id: 'bot-2', bot_status: 'completed' }),
    ]

    const result = buildGroupCollaboration(events, [WRITER, RESEARCHER, REVIEWER], false)

    expect(result.members[0].reason).toBe('You @-mentioned it; it handled this round')
    expect(result.members[1].reason).toBe('You @-mentioned it; it handled this round')
    expect(result.members[2].reason).toBe('Not involved this round')
  })

  it('有结果时说明优先级为 @ 提及 > 协调者分派 > 本轮回复', () => {
    const events: SSEEventData[] = [
      userMessage('请 @writer 处理'),
      delegate([{ role: 'writer' }, { role: 'researcher' }]),
      assistantMessage({ bot_id: 'bot-1', bot_status: 'completed' }),
      assistantMessage({ bot_id: 'bot-2', bot_status: 'completed' }),
      assistantMessage({ bot_id: 'bot-3', bot_status: 'completed' }),
    ]

    const result = buildGroupCollaboration(events, [WRITER, RESEARCHER, REVIEWER], false)

    expect(result.members.map((row) => row.reason)).toEqual([
      'You @-mentioned it; it handled this round',
      'Dispatched by the coordinator',
      'Participated in replies this round',
    ])
  })

  it('已分派未返回时 @ 提及不改变等待文案；未分派被 @ 时给出无结果说明', () => {
    const events: SSEEventData[] = [
      userMessage('请 @writer 和 @reviewer 处理'),
      delegate([{ role: 'writer' }]),
    ]

    const result = buildGroupCollaboration(events, [WRITER, REVIEWER], false)

    expect(result.members[0]).toMatchObject({
      status: 'unfinished',
      reason: 'Dispatched by the coordinator, waiting for a response',
      error: "The session ended without receiving this bot's result",
    })
    expect(result.members[1]).toMatchObject({
      status: 'idle',
      reason: 'You @-mentioned it, but it returned no result this round',
    })
  })
})

describe('group-collaboration 等待态、摘要与结构', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'en-US'
  })

  afterEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'en-US'
  })

  it('运行中已分派成员为 running 且 waiting=true，摘要优先提示未返回数量', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      delegate([{ role: 'writer' }]),
      assistantMessage({ bot_id: 'bot-2', bot_status: 'failed', bot_error: '失败' }),
    ]

    const result = buildGroupCollaboration(events, [WRITER, RESEARCHER], true)

    expect(result.members[0].status).toBe('running')
    expect(result.pending).toHaveLength(1)
    expect(result.pending[0].error).toBeUndefined()
    expect(result.failed).toHaveLength(1)
    expect(result.waiting).toBe(true)
    expect(result.summary).toBe('1 bots have not returned and are still running')
  })

  it('会话结束时未返回成员标 unfinished 并带错误文案', () => {
    const events: SSEEventData[] = [userMessage('开始'), delegate([{ role: 'writer' }])]

    const result = buildGroupCollaboration(events, [WRITER], false)

    expect(result.members[0]).toMatchObject({
      status: 'unfinished',
      error: "The session ended without receiving this bot's result",
    })
    expect(result.pending).toHaveLength(0)
    expect(result.waiting).toBe(false)
    expect(result.summary).toBe('1 bots returned no result')
  })

  it('失败摘要优先于未返回摘要', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      delegate([{ role: 'writer' }, { role: 'researcher' }]),
      assistantMessage({ bot_id: 'bot-2', bot_status: 'failed', bot_error: '失败' }),
    ]

    const result = buildGroupCollaboration(events, [WRITER, RESEARCHER], false)

    expect(result.summary).toBe('1 bots failed')
  })

  it('运行中但全员未参与时提示尚未分派', () => {
    const result = buildGroupCollaboration([userMessage('开始')], [WRITER], true)

    expect(result.summary).toBe('This round has not been dispatched to any bot yet')
  })

  it('运行中已有结果且无待返回时不提示未分派，直接判已完成', () => {
    const events: SSEEventData[] = [
      userMessage('开始'),
      assistantMessage({ bot_id: 'bot-1', bot_status: 'completed' }),
    ]

    const result = buildGroupCollaboration(events, [WRITER], true)

    expect(result.summary).toBe('Collaboration in this round is complete')
    expect(result.waiting).toBe(false)
  })

  it('保持既有返回结构（idle 行无 error 字段，结果行保留 error 字段）', () => {
    const idle = buildGroupCollaboration([], [WRITER], false)
    expect(idle).toStrictEqual({
      members: [
        {
          botId: 'bot-1',
          name: 'Writer',
          slug: 'writer',
          role: 'member',
          status: 'idle',
          reason: 'Not involved this round',
        },
      ],
      pending: [],
      failed: [],
      waiting: false,
      summary: 'Collaboration in this round is complete',
    })

    const completed = buildGroupCollaboration(
      [userMessage('开始'), assistantMessage({ bot_id: 'bot-1', bot_status: 'completed' })],
      [WRITER],
      false,
    )
    expect(completed.members[0]).toStrictEqual({
      botId: 'bot-1',
      name: 'Writer',
      slug: 'writer',
      role: 'member',
      status: 'completed',
      reason: 'Participated in replies this round',
      error: undefined,
    })
  })

  it('按当前界面语言输出文案（zh-CN）', () => {
    document.cookie = `${LOCALE_COOKIE}=zh-CN; path=/`
    const events: SSEEventData[] = [
      userMessage('请 @writer 处理'),
      delegate([{ role: 'researcher' }]),
    ]

    const result = buildGroupCollaboration(events, [WRITER, RESEARCHER], true)

    expect(result.members[0].reason).toBe('你 @ 了它，但本轮没有返回结果')
    expect(result.members[1].reason).toBe('由协调者分派任务，等待返回')
    expect(result.summary).toBe('还有 1 个 Bot 未返回，仍在执行')
  })
})
