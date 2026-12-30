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
import { deriveWaitStatus, resolveWaitStatus } from './wait-status'
import type { SSEEventData } from '@/lib/api/types'
import { LOCALE_COOKIE } from '@/i18n/config'

const NOW = 1_700_000_100_000
const ROUND_AT = 1_700_000_000

const withTs = (createdAt?: unknown): Record<string, unknown> =>
  createdAt === undefined ? {} : { created_at: createdAt }

const message = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'message', data }) as unknown as SSEEventData
const user = (createdAt?: unknown): SSEEventData =>
  message({ role: 'user', message: '问题', ...withTs(createdAt) })
const assistant = (data: Record<string, unknown>): SSEEventData =>
  message({ role: 'assistant', ...data })
const plan = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'plan', data }) as unknown as SSEEventData
const step = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'step', data }) as unknown as SSEEventData
const tool = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'tool', data }) as unknown as SSEEventData
const wait = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'wait', data }) as unknown as SSEEventData
const titleEvent = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'title', data }) as unknown as SSEEventData

function derive(events: SSEEventData[], sessionStatus?: string | null) {
  return deriveWaitStatus({ events, sessionStatus, nowMs: NOW })
}

describe('wait-status 开关与默认阶段', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'en-US'
  })

  it('关闭时返回 null，开启时与直接派生结果一致', () => {
    const events = [user(ROUND_AT)]
    expect(resolveWaitStatus({ enabled: false, events, sessionStatus: 'running', nowMs: NOW })).toBeNull()
    expect(resolveWaitStatus({ enabled: true, events, sessionStatus: 'running', nowMs: NOW })).toEqual(
      deriveWaitStatus({ events, sessionStatus: 'running', nowMs: NOW }),
    )
  })

  it('无事件时处于规划阶段', () => {
    expect(derive([])).toEqual({
      phase: 'planning',
      phaseLabel: 'Planning',
      action: 'Breaking down the task',
      waitingOn: null,
      startedAtMs: null,
      elapsedSec: 0,
      silentSec: 0,
      stalled: false,
    })
  })

  it('仅用户消息时从该消息起算并保持规划阶段', () => {
    expect(derive([user(ROUND_AT)])).toEqual({
      phase: 'planning',
      phaseLabel: 'Planning',
      action: 'Breaking down the task',
      waitingOn: null,
      startedAtMs: ROUND_AT * 1000,
      elapsedSec: 100,
      silentSec: 100,
      stalled: true,
    })
  })

  it('会话状态 pending 时处于准备阶段', () => {
    const status = derive([], 'pending')
    expect(status.phase).toBe('preparing')
    expect(status.phaseLabel).toBe('Preparing')
    expect(status.action).toBe('Preparing the runtime environment')
    expect(status.waitingOn).toBeNull()
  })
})

describe('wait-status 执行阶段动作', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'en-US'
  })

  it('运行中步骤描述截断到 40 字符并带省略号', () => {
    const description = 'a'.repeat(45)
    const status = derive([
      user(ROUND_AT),
      step({ created_at: ROUND_AT + 10, status: 'running', description }),
    ])
    expect(status.phase).toBe('executing')
    expect(status.phaseLabel).toBe('Executing')
    expect(status.action).toBe(`Running: ${'a'.repeat(40)}…`)
    expect(status.waitingOn).toBeNull()
    expect(status.elapsedSec).toBe(100)
    expect(status.silentSec).toBe(90)
  })

  it('非运行中步骤且无工具时回退准备第一步文案', () => {
    const status = derive([
      user(ROUND_AT),
      step({ created_at: ROUND_AT, status: 'completed', description: 'done' }),
    ])
    expect(status.phase).toBe('executing')
    expect(status.action).toBe('Preparing the first step')
    expect(status.waitingOn).toBeNull()
  })

  it('运行中步骤缺描述时优先展示工具文案', () => {
    const status = derive([
      user(ROUND_AT),
      step({ created_at: ROUND_AT, status: 'running' }),
      tool({
        created_at: ROUND_AT,
        name: 'shell',
        function: 'shell_execute',
        args: { command: 'ls -la' },
      }),
    ])
    expect(status.phase).toBe('executing')
    expect(status.action).toBe('Running command ls -la')
  })

  it('工具字段缺失时降级为通用文案', () => {
    const status = derive([user(ROUND_AT), tool({ created_at: ROUND_AT })])
    expect(status.phase).toBe('executing')
    expect(status.action).toBe('Performing an operation')
  })

  it('计划事件保留已有步骤且旧载荷缺 steps 时不覆盖此前计划', () => {
    const first = plan({ created_at: ROUND_AT, steps: [{ id: 's1', description: 'd', status: 'pending' }] })
    expect(derive([user(ROUND_AT), first]).phase).toBe('executing')
    expect(derive([user(ROUND_AT), first, plan({ created_at: ROUND_AT + 1 })]).phase).toBe('executing')
    expect(derive([user(ROUND_AT), plan({ created_at: ROUND_AT, steps: [] })]).phase).toBe('executing')
  })
})

describe('wait-status 等待输入与异步任务', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'en-US'
  })

  it('wait 事件带合法异步句柄时展示任务数量与名称', () => {
    const status = derive([
      user(ROUND_AT),
      wait({
        created_at: ROUND_AT + 5,
        async_handles: [
          { task_id: 't1', tool_name: ' shell ' },
          { task_id: 't2' },
          { task_id: '  ', tool_name: ' ' },
          null,
          {},
          'bad',
        ],
      }),
    ])
    expect(status.phase).toBe('waiting_input')
    expect(status.phaseLabel).toBe('Waiting')
    expect(status.action).toBe('Waiting for 2 background tasks to return')
    expect(status.waitingOn).toBe('Background tasks: shell, t2')
    expect(status.stalled).toBe(false)
  })

  it('wait 事件缺少或非法 async_handles 时降级为等待确认', () => {
    expect(derive([user(ROUND_AT), wait({ created_at: ROUND_AT, async_handles: 'bad' })])).toMatchObject({
      phase: 'waiting_input',
      action: 'Waiting for your confirmation or more information',
      waitingOn: 'Your reply',
    })
    expect(derive([user(ROUND_AT), wait({ created_at: ROUND_AT })])).toMatchObject({
      phase: 'waiting_input',
      action: 'Waiting for your confirmation or more information',
      waitingOn: 'Your reply',
    })
  })

  it('提问消息带流式标记时展示待回答文案并截断 60 字符', () => {
    const short = derive([
      user(ROUND_AT),
      wait({ created_at: ROUND_AT }),
      assistant({
        created_at: ROUND_AT + 1,
        is_ask: true,
        is_streaming: true,
        message: 'Need more details',
      }),
    ])
    expect(short.phase).toBe('waiting_input')
    expect(short.action).toBe('Waiting for your answer')
    expect(short.waitingOn).toBe('Waiting for answer: Need more details')

    const longText = 'x'.repeat(70)
    const long = derive([
      user(ROUND_AT),
      wait({ created_at: ROUND_AT }),
      assistant({
        created_at: ROUND_AT + 1,
        is_ask: true,
        is_streaming: true,
        message: `  ${longText}  `,
      }),
    ])
    expect(long.waitingOn).toBe(`Waiting for answer: ${'x'.repeat(60)}…`)
  })

  it('提问消息为空时忽略并回退等待确认', () => {
    const status = derive([
      user(ROUND_AT),
      wait({ created_at: ROUND_AT }),
      assistant({ created_at: ROUND_AT + 1, is_ask: true, is_streaming: true, message: '   ' }),
    ])
    expect(status.phase).toBe('waiting_input')
    expect(status.action).toBe('Waiting for your confirmation or more information')
  })

  it('心跳消息不解除等待态，异步句柄保留', () => {
    const status = derive([
      user(ROUND_AT),
      wait({ created_at: ROUND_AT, async_handles: [{ tool_name: 'shell' }] }),
      assistant({
        created_at: ROUND_AT + 5,
        is_streaming: true,
        is_heartbeat: true,
        message: '异步任务[shell]仍在执行中',
      }),
    ])
    expect(status.phase).toBe('waiting_input')
    expect(status.action).toBe('Waiting for 1 background tasks to return')
    expect(status.waitingOn).toBe('Background tasks: shell')
  })

  it('非心跳且非流式的助手消息到达后解除等待态', () => {
    const status = derive([
      user(ROUND_AT),
      wait({ created_at: ROUND_AT, async_handles: [{ tool_name: 'shell' }] }),
      assistant({ created_at: ROUND_AT + 5, message: '完整正文' }),
    ])
    expect(status.phase).toBe('planning')
    expect(status.action).toBe('Breaking down the task')
    expect(status.waitingOn).toBeNull()
  })

  it('非心跳流式正文仍保留等待态', () => {
    const status = derive([
      user(ROUND_AT),
      wait({ created_at: ROUND_AT, async_handles: [{ tool_name: 'shell' }] }),
      assistant({ created_at: ROUND_AT + 5, is_streaming: true, message: '部分正文' }),
    ])
    expect(status.phase).toBe('waiting_input')
    expect(status.action).toBe('Waiting for 1 background tasks to return')
    expect(status.waitingOn).toBe('Background tasks: shell')
  })

  it('等待态优先于 pending 会话状态', () => {
    const status = derive([user(ROUND_AT), wait({ created_at: ROUND_AT })], 'pending')
    expect(status.phase).toBe('waiting_input')
  })
})

describe('wait-status 阶段优先级与进展重置', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'en-US'
  })

  it('非思考最终答案进入已完成阶段且不提示卡住', () => {
    const status = derive([
      user(ROUND_AT),
      assistant({ created_at: ROUND_AT, is_final: true, message: 'done' }),
    ])
    expect(status.phase).toBe('idle')
    expect(status.phaseLabel).toBe('Done')
    expect(status.action).toBe('This round is complete')
    expect(status.waitingOn).toBeNull()
    expect(status.stalled).toBe(false)
  })

  it('思考聚合最终消息不视为收口', () => {
    const status = derive([
      user(ROUND_AT),
      assistant({ created_at: ROUND_AT, is_final: true, is_thinking: true, message: 'think' }),
    ])
    expect(status.phase).toBe('planning')
  })

  it('已完成优先于等待输入与 pending', () => {
    const status = derive(
      [user(ROUND_AT), assistant({ created_at: ROUND_AT, is_final: true, message: 'done' })],
      'pending',
    )
    expect(status.phase).toBe('idle')
  })

  it('等待后的进展事件撤销等待态与已完成标记', () => {
    const base = [user(ROUND_AT), wait({ created_at: ROUND_AT, async_handles: [{ tool_name: 'shell' }] })]
    const afterStep = derive([...base, step({ created_at: ROUND_AT + 1, status: 'completed' })])
    expect(afterStep.phase).toBe('executing')
    expect(afterStep.action).toBe('Preparing the first step')
    expect(afterStep.waitingOn).toBeNull()

    const afterPlan = derive([...base, plan({ created_at: ROUND_AT + 1, steps: [] })])
    expect(afterPlan.phase).toBe('executing')
    expect(afterPlan.waitingOn).toBeNull()

    const afterTool = derive([...base, tool({ created_at: ROUND_AT + 1, name: 'file', function: 'read_file', args: {} })])
    expect(afterTool.phase).toBe('executing')
    expect(afterTool.waitingOn).toBeNull()

    const finalFirst = [user(ROUND_AT), assistant({ created_at: ROUND_AT, is_final: true, message: 'done' })]
    expect(derive([...finalFirst, step({ created_at: ROUND_AT + 1, status: 'completed' })]).phase).toBe('executing')
    expect(derive([...finalFirst, wait({ created_at: ROUND_AT + 1 })]).phase).toBe('waiting_input')
  })
})

describe('wait-status 轮次隔离、时间与本地化', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'en-US'
  })

  it('仅统计最后一条用户消息之后的事件', () => {
    const status = derive([
      user(ROUND_AT - 1000),
      assistant({ created_at: ROUND_AT - 900, is_final: true, message: 'old done' }),
      step({ created_at: ROUND_AT - 800, status: 'running', description: 'old step' }),
      user(ROUND_AT),
      titleEvent({ created_at: ROUND_AT + 50, title: '标题' }),
    ])
    expect(status.phase).toBe('planning')
    expect(status.startedAtMs).toBe(ROUND_AT * 1000)
    expect(status.elapsedSec).toBe(100)
    expect(status.silentSec).toBe(50)
    expect(status.stalled).toBe(false)
  })

  it('支持毫秒时间戳并忽略非法时间戳', () => {
    const msStatus = derive([
      user(ROUND_AT),
      step({ created_at: (ROUND_AT + 5) * 1000, status: 'running', description: 'd' }),
    ])
    expect(msStatus.startedAtMs).toBe(ROUND_AT * 1000)
    expect(msStatus.silentSec).toBe(95)

    const invalidStatus = derive([
      user(),
      step({ created_at: 0, status: 'running', description: 'd' }),
      tool({ created_at: 'abc' }),
    ])
    expect(invalidStatus.phase).toBe('executing')
    expect(invalidStatus.startedAtMs).toBeNull()
    expect(invalidStatus.elapsedSec).toBe(0)
    expect(invalidStatus.silentSec).toBe(0)
    expect(invalidStatus.stalled).toBe(false)
  })

  it('未来时间戳不会产生负的等待秒数或静默秒数', () => {
    const status = derive([user(ROUND_AT + 500)])
    expect(status.startedAtMs).toBe((ROUND_AT + 500) * 1000)
    expect(status.elapsedSec).toBe(0)
    expect(status.silentSec).toBe(0)
    expect(status.stalled).toBe(false)
  })

  it('静默达到 60 秒才判定卡住，等待输入与已完成不提示卡住', () => {
    const at60 = NOW / 1000 - 60
    const at59 = NOW / 1000 - 59
    expect(derive([user(at60), step({ created_at: at60, status: 'completed' })]).stalled).toBe(true)
    expect(derive([user(at59), step({ created_at: at59, status: 'completed' })]).stalled).toBe(false)
    expect(derive([user(at60), wait({ created_at: at60 })]).stalled).toBe(false)
    expect(
      derive([user(at60), assistant({ created_at: at60, is_final: true, message: 'done' })]).stalled,
    ).toBe(false)
  })

  it('中文文案与分隔符保持既有译文', () => {
    document.documentElement.lang = 'zh-CN'
    const waiting = derive([
      user(ROUND_AT),
      wait({
        created_at: ROUND_AT,
        async_handles: [{ tool_name: 'shell' }, { task_id: 't2' }],
      }),
    ])
    expect(waiting.phaseLabel).toBe('等待中')
    expect(waiting.action).toBe('正在等待 2 个后台任务返回结果')
    expect(waiting.waitingOn).toBe('后台任务：shell、t2')

    const planning = derive([])
    expect(planning.phaseLabel).toBe('规划中')
    expect(planning.action).toBe('正在拆解任务')
  })
})
