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

import { describe, expect, it } from 'vitest'
import type { TimelineItem } from '@/lib/session/session-events'
import {
  buildTimelineUnits,
  findLatestTool,
  resolveConversationKbIds,
  resolveSessionProjectId,
  shouldShowEmptyTimeline,
  shouldShowThinking,
} from './session-conversation'

const user = (id: string): TimelineItem =>
  ({
    kind: 'user',
    id,
    data: { role: 'user', message: id, event_id: id },
  }) as unknown as TimelineItem

const assistant = (id: string): TimelineItem =>
  ({
    kind: 'assistant',
    id,
    data: { role: 'assistant', message: id, event_id: id },
  }) as unknown as TimelineItem

const attachments = (id: string, role: 'user' | 'assistant' = 'user'): TimelineItem => ({
  kind: 'attachments',
  id,
  role,
  files: [],
})

const toolItem = (id: string, name: string, fn: string): TimelineItem =>
  ({
    kind: 'tool',
    id,
    data: { name, function: fn },
  }) as unknown as TimelineItem

describe('buildTimelineUnits', () => {
  it('多回复轮次折叠中间内容并保留最后一条总结与轮次标题', () => {
    const timeline: TimelineItem[] = [
      user('u1'),
      assistant('a1'),
      assistant('a2'),
      user('u2'),
      assistant('a3'),
    ]
    const units = buildTimelineUnits(
      timeline,
      false,
      [
        { status: 'completed', duration: '3s' },
        { status: 'running', duration: '1s' },
      ],
      1,
      new Set<number>(),
    )
    expect(units.map((unit) => unit.kind)).toEqual([
      'single',
      'round-header',
      'process-group',
      'single',
      'single',
      'round-header',
      'single',
    ])
    expect(units[1]).toEqual({
      kind: 'round-header',
      id: 'round-header-a1',
      status: 'completed',
      duration: '3s',
    })
    expect(units[2]).toMatchObject({
      kind: 'process-group',
      replyCount: 1,
      stepCount: 0,
      collapsed: true,
      executing: false,
    })
    expect(units[3]).toMatchObject({ kind: 'single', index: 2, executing: false })
    expect(units[6]).toMatchObject({ kind: 'single', index: 4, executing: true })
  })

  it('被打断的轮次在执行中不再标记 executing 并在末尾追加打断标记', () => {
    const timeline: TimelineItem[] = [user('u1'), assistant('a1')]
    const units = buildTimelineUnits(
      timeline,
      false,
      [{ status: 'running', duration: '2s' }],
      0,
      new Set<number>([0]),
    )
    expect(units.map((unit) => unit.kind)).toEqual(['single', 'round-header', 'single', 'interrupted'])
    expect(units[2]).toMatchObject({ kind: 'single', index: 1, executing: false })
    expect(units[3]).toEqual({ kind: 'interrupted', id: 'interrupted-a1' })
  })

  it('首条用户消息之前的内容不携带轮次状态，附件同样作为轮次起点', () => {
    const timeline: TimelineItem[] = [
      assistant('intro'),
      user('u1'),
      attachments('att1', 'user'),
      assistant('a1'),
    ]
    const units = buildTimelineUnits(timeline, true, [], 0, new Set<number>())
    const headers = units.filter((unit) => unit.kind === 'round-header')
    expect(headers).toHaveLength(2)
    expect(headers[0]).toMatchObject({ status: null, duration: null })
    expect(headers[1]).toMatchObject({ status: null, duration: null })
    expect(units.map((unit) => unit.kind)).toEqual([
      'round-header',
      'single',
      'single',
      'single',
      'round-header',
      'single',
    ])
  })
})

describe('findLatestTool', () => {
  it('跳过 message 类工具并取最后一个非 message 工具', () => {
    const timeline: TimelineItem[] = [
      toolItem('t1', 'shell', 'shell_execute'),
      toolItem('t2', 'message', 'message_notify_user'),
    ]
    expect(findLatestTool(timeline)?.name).toBe('shell')
  })

  it('工具位于 step 内时从后向前查找', () => {
    const inner = toolItem('t1', 'shell', 'shell_execute')
    const timeline: TimelineItem[] = [
      {
        kind: 'step',
        id: 's1',
        data: {} as never,
        tools: [(inner as Extract<TimelineItem, { kind: 'tool' }>).data],
      },
    ]
    expect(findLatestTool(timeline)?.name).toBe('shell')
  })

  it('没有可用工具时返回 null', () => {
    expect(findLatestTool([])).toBeNull()
    expect(findLatestTool([toolItem('t1', 'message', 'message_notify_user')])).toBeNull()
  })
})

describe('shouldShowThinking', () => {
  const base = {
    timelineLength: 1,
    streaming: false,
    initialSendPending: false,
    hasWaitStatus: false,
    activeRoundIndex: 0,
    interruptedRounds: new Set<number>(),
  }

  it('运行中、等待用户输入、pending 有历史与流式窗口都展示', () => {
    expect(shouldShowThinking({ ...base, sessionStatus: 'running' })).toBe(true)
    expect(shouldShowThinking({ ...base, sessionStatus: 'waiting', hasWaitStatus: true })).toBe(true)
    expect(shouldShowThinking({ ...base, sessionStatus: 'pending', timelineLength: 2 })).toBe(true)
    expect(shouldShowThinking({ ...base, sessionStatus: 'completed', streaming: true })).toBe(true)
    expect(shouldShowThinking({ ...base, sessionStatus: 'completed', initialSendPending: true })).toBe(true)
  })

  it('新建 pending 会话、无明显等待状态与已结束会话不展示', () => {
    expect(shouldShowThinking({ ...base, sessionStatus: 'pending', timelineLength: 0 })).toBe(false)
    expect(shouldShowThinking({ ...base, sessionStatus: 'waiting', hasWaitStatus: false })).toBe(false)
    expect(shouldShowThinking({ ...base, sessionStatus: 'completed' })).toBe(false)
  })

  it('被打断的当前轮次不展示任何动效', () => {
    expect(
      shouldShowThinking({
        ...base,
        sessionStatus: 'running',
        interruptedRounds: new Set<number>([0]),
      }),
    ).toBe(false)
  })
})

describe('shouldShowEmptyTimeline', () => {
  it('无消息且不在流式/初始发送窗口时展示空状态', () => {
    expect(shouldShowEmptyTimeline({ timelineLength: 0, streaming: false })).toBe(true)
    expect(shouldShowEmptyTimeline({ timelineLength: 0, streaming: true })).toBe(false)
    expect(shouldShowEmptyTimeline({ timelineLength: 0, streaming: false, hasInitialMessage: true })).toBe(false)
    expect(shouldShowEmptyTimeline({ timelineLength: 1, streaming: false })).toBe(false)
  })
})

describe('resolveSessionProjectId', () => {
  it('仅字符串视为项目 ID', () => {
    expect(resolveSessionProjectId('p1')).toBe('p1')
    expect(resolveSessionProjectId(undefined)).toBeNull()
    expect(resolveSessionProjectId(null)).toBeNull()
    expect(resolveSessionProjectId(123)).toBeNull()
  })
})

describe('resolveConversationKbIds', () => {
  it('详情值优先，其次全局列表值，均为空返回空数组', () => {
    expect(resolveConversationKbIds(['s1'], ['g1'])).toEqual(['s1'])
    expect(resolveConversationKbIds(undefined, ['g1'])).toEqual(['g1'])
    expect(resolveConversationKbIds(undefined, undefined)).toEqual([])
  })
})
