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

import { beforeEach, describe, expect, it } from 'vitest'
import {
  appendServerEvent, buildLocalUserMessageEvent, describeQueuedEvent, eventsToTimeline,
  formatDuration, getLatestActivityText, mergeServerEvents, resolveAttachmentStatus, upsertSessionFile,
} from './session-events'
import type { TimelineItem } from './session-events'
import type { SessionFile, SSEEventData } from '@/lib/api/types'
import { LOCALE_COOKIE } from '@/i18n/config'

/** 切换当前界面语言(通过 <html lang>, 与浏览器侧解析同源) */
function useLocale(locale: 'en-US' | 'zh-CN') {
  document.documentElement.lang = locale
}

describe('session-events 用户可见文案', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    useLocale('en-US')
  })

  it('时长按英文输出', () => {
    expect(formatDuration(45)).toBe('45s')
    expect(formatDuration(200)).toBe('3m 20s')
    expect(formatDuration(120)).toBe('2m')
    expect(formatDuration(3900)).toBe('1h 5m')
    expect(formatDuration(7200)).toBe('2h')
  })

  it('时长按中文输出(与改造前逐字一致)', () => {
    useLocale('zh-CN')
    expect(formatDuration(45)).toBe('45秒')
    expect(formatDuration(200)).toBe('3分20秒')
    expect(formatDuration(120)).toBe('2分钟')
    expect(formatDuration(3900)).toBe('1小时5分')
    expect(formatDuration(7200)).toBe('2小时')
  })

  it('排队回执按语言输出', () => {
    expect(describeQueuedEvent({ position: 3 } as never)).toBe(
      'Queued after the current task (position 3)',
    )
    expect(describeQueuedEvent(null)).toBe('Queued after the current task')

    useLocale('zh-CN')
    expect(describeQueuedEvent({ position: 3 } as never)).toBe('已排到当前任务之后（第 3 位）')
    expect(describeQueuedEvent(null)).toBe('已排到当前任务之后')
  })
})

describe('eventsToTimeline 轮次文件隔离', () => {
  /** 构造带附件的助手最终消息(与后端最终答案事件同形) */
  const finalAssistant = (message: string, files: Array<[string, string]>) =>
    ({
      type: 'message',
      data: {
        role: 'assistant',
        message,
        is_final: true,
        attachments: files.map(([filename, filepath]) => ({
          file_id: filepath,
          filename,
          filepath,
        })),
      },
    }) as unknown as SSEEventData

  const userMessage = (message: string) =>
    ({ type: 'message', data: { role: 'user', message } }) as unknown as SSEEventData

  const assistantAttachmentItems = (events: SSEEventData[]) =>
    eventsToTimeline(events).filter(
      (it): it is Extract<TimelineItem, { kind: 'attachments' }> =>
        it.kind === 'attachments' && it.role === 'assistant',
    )

  it('后续轮次不重复展示历史轮次已出卡的交付附件', () => {
    const items = assistantAttachmentItems([
      userMessage('第一轮'),
      finalAssistant('第一轮交付', [
        ['海外VPS指南.html', '/home/ubuntu/海外VPS指南.html'],
      ]),
      userMessage('第二轮'),
      finalAssistant('第二轮交付', [
        ['Linode指南.html', '/home/ubuntu/Linode指南.html'],
        ['海外VPS指南.html', '/home/ubuntu/海外VPS指南.html'],
      ]),
    ])

    expect(items).toHaveLength(2)
    expect(items[0].files.map((f) => f.filename)).toEqual(['海外VPS指南.html'])
    expect(items[1].files.map((f) => f.filename)).toEqual(['Linode指南.html'])
  })

  it('本轮只重写历史同名文件且无新增文件时不渲染空附件行', () => {
    const items = assistantAttachmentItems([
      userMessage('第一轮'),
      finalAssistant('第一轮交付', [['报告.html', '/home/ubuntu/报告.html']]),
      userMessage('第二轮'),
      finalAssistant('第二轮交付', [['报告.html', '/home/ubuntu/报告.html']]),
    ])

    expect(items).toHaveLength(1)
    expect(items[0].files.map((f) => f.filename)).toEqual(['报告.html'])
  })
})


describe('会话恢复和回显', function sessionEvents() {
  function user(id: string): SSEEventData {
    return { type: 'message', data: { role: 'user', message: 'continue', event_id: id } } as SSEEventData
  }

  it('每次回显仅确认一次，旧记录不能确认新的同文消息', function confirmOnce() {
    const first = buildLocalUserMessageEvent('continue')
    const second = buildLocalUserMessageEvent('continue')
    const pending = [user('old'), first, second]
    expect(mergeServerEvents(pending, [user('old')])).toEqual(pending)
    const one = mergeServerEvents(pending, [user('old'), user('new')])
    expect(one).toEqual([user('old'), user('new'), second])
    expect(appendServerEvent([first, second], user('new'))).toEqual([user('new'), second])
    expect(mergeServerEvents(one, [user('old'), user('new'), user('last')])).toHaveLength(3)
  })

  it('继续锚点对应所点的错误，首轮指令也保留在锚点之前', function resumeAtError() {
    const events = [user('first'), { type: 'error', data: { event_id: 'failed', error: 'oops' } }, user('second')]
    const card = eventsToTimeline(events as SSEEventData[]).find(function isError(item) {
      return item.kind === 'error'
    })
    expect(card).toMatchObject({ resumeAnchor: 'failed' })
  })

  it('同路径的两个文件按编号更新，实时与重载引用保持一致', function matchFileVersion() {
    const old: SessionFile = {
      id: 'old', filename: 'report.pdf', filepath: '/report.pdf', size: 100,
      extension: 'pdf', key: 'old', content_type: 'application/pdf', sync_status: 'SYNCED',
    }
    const current = { ...old, id: 'new', key: 'new', size: 200 }
    const live = upsertSessionFile([old], current)
    expect(live).toEqual([old, current])
    for (const files of [live, [current, old]]) {
      expect(resolveAttachmentStatus(current, files)).toMatchObject({ id: 'new', size: 200 })
      expect(resolveAttachmentStatus(old, files)).toMatchObject({ id: 'old', size: 100 })
    }
    const withoutPath = { ...current, filepath: undefined, sync_status: 'SYNCING' }
    expect(resolveAttachmentStatus(withoutPath, live).sync_status).toBe('SYNCED')
    const pending = { ...current, id: 'temp', sync_status: 'SYNCING' }
    expect(resolveAttachmentStatus(pending, live)).toMatchObject({ id: 'new', sync_status: 'SYNCED' })
    expect(upsertSessionFile([old, pending], current)).toEqual(live)
  })
})

describe('心跳消息与最终答案替换', function heartbeatStreaming() {
  type MessageData = {
    role?: string
    message?: string
    is_heartbeat?: boolean
    is_streaming?: boolean
    is_thinking?: boolean
  }

  const messageEvent = (data: MessageData & Record<string, unknown>): SSEEventData =>
    ({ type: 'message', data }) as unknown as SSEEventData
  const userEvent = (): SSEEventData => messageEvent({ role: 'user', message: '你好', event_id: 'u1' })
  const heartbeatEvent = (text: string, flagged: boolean): SSEEventData =>
    messageEvent({
      role: 'assistant',
      message: text,
      is_streaming: true,
      is_final: false,
      is_thinking: false,
      ...(flagged ? { is_heartbeat: true } : {}),
      event_id: `hb-${text}`,
    })
  const titleEvent = (): SSEEventData =>
    ({ type: 'title', data: { title: '你好', event_id: 't1' } }) as unknown as SSEEventData
  const finalEvent = (text: string, isThinking = false): SSEEventData =>
    messageEvent({
      role: 'assistant',
      message: text,
      is_final: true,
      is_thinking: isThinking,
      event_id: `final-${text}`,
    })

  function appendAll(events: SSEEventData[]): SSEEventData[] {
    return events.reduce<SSEEventData[]>((prev, ev) => appendServerEvent(prev, ev), [])
  }

  function assistantTexts(events: SSEEventData[]): string[] {
    return eventsToTimeline(events)
      .filter((item) => item.kind === 'assistant')
      .map((item) => (item.kind === 'assistant' ? item.data.message : ''))
  }

  it('直答首轮心跳与最终答案之间夹着 title 时，心跳被原位替换且时间线只保留最终答案', function directReplyFirstTurn() {
    const events = appendAll([
      userEvent(),
      heartbeatEvent('正在思考，请稍候...', true),
      heartbeatEvent('正在思考，请稍候...', true),
      titleEvent(),
      finalEvent('你好！有什么可以帮你？'),
    ])
    expect(
      events.filter((ev) => ev.type === 'message' && (ev.data as MessageData).is_heartbeat === true),
    ).toHaveLength(0)
    expect(eventsToTimeline(events).map((item) => item.kind)).toEqual(['user', 'assistant'])
    expect(assistantTexts(events)).toEqual(['你好！有什么可以帮你？'])
  })

  it('心跳进行中不进入时间线，并作为活动文案展示', function heartbeatActivity() {
    const events = appendAll([userEvent(), heartbeatEvent('正在思考，请稍候...', true)])
    expect(eventsToTimeline(events).map((item) => item.kind)).toEqual(['user'])
    expect(getLatestActivityText(events)).toBe('正在思考，请稍候...')
  })

  it('旧后端缺 is_heartbeat 时按中英文前缀兜底过滤心跳', function legacyPrefixFallback() {
    const chinese = appendAll([
      userEvent(),
      heartbeatEvent('正在思考，请稍候...', false),
      titleEvent(),
      finalEvent('你好！'),
    ])
    expect(assistantTexts(chinese)).toEqual(['你好！'])
    expect(eventsToTimeline(chinese).map((item) => item.kind)).toEqual(['user', 'assistant'])

    const english = appendAll([userEvent(), heartbeatEvent('Thinking, please wait...', false)])
    expect(eventsToTimeline(english).map((item) => item.kind)).toEqual(['user'])
  })

  it('最终答案不替换思考流式消息，思考聚合仍按 is_thinking 分组', function finalKeepsThinking() {
    const events = appendAll([
      userEvent(),
      messageEvent({ role: 'assistant', message: '思考中', is_streaming: true, is_thinking: true }),
      finalEvent('最终答案'),
    ])
    expect(eventsToTimeline(events).map((item) => item.kind)).toEqual(['user', 'thought', 'assistant'])
    expect(assistantTexts(events)).toEqual(['最终答案'])
  })
})
