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
import { eventsToTimeline, getLatestPlanFromEvents } from './session-events'
import type { TimelineItem } from './session-events'
import type { SSEEventData } from '@/lib/api/types'

type StepItem = Extract<TimelineItem, { kind: 'step' }>
type AssistantItem = Extract<TimelineItem, { kind: 'assistant' }>
type UserItem = Extract<TimelineItem, { kind: 'user' }>
type AttachmentItem = Extract<TimelineItem, { kind: 'attachments' }>
type ErrorItem = Extract<TimelineItem, { kind: 'error' }>
type LocalFilesItem = Extract<TimelineItem, { kind: 'local_files' }>
type UploadedFilesItem = Extract<TimelineItem, { kind: 'uploaded_files' }>

const message = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'message', data }) as unknown as SSEEventData
const user = (text: string, extra: Record<string, unknown> = {}): SSEEventData =>
  message({ role: 'user', message: text, event_id: `u-${text}`, ...extra })
const assistant = (text: string, extra: Record<string, unknown> = {}): SSEEventData =>
  message({ role: 'assistant', message: text, event_id: `a-${text}`, ...extra })
const step = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'step', data }) as unknown as SSEEventData
const tool = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'tool', data }) as unknown as SSEEventData
const errorEvent = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'error', data }) as unknown as SSEEventData
const plan = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'plan', data }) as unknown as SSEEventData
const skillEvent = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'skill', data }) as unknown as SSEEventData
const suggestionEvent = (data: Record<string, unknown>): SSEEventData =>
  ({ type: 'skill_suggestion', data }) as unknown as SSEEventData

function ofKind<K extends TimelineItem['kind']>(items: TimelineItem[], kind: K) {
  return items.filter((item): item is Extract<TimelineItem, { kind: K }> => item.kind === kind)
}

describe('eventsToTimeline 消息事件', () => {
  it('用户消息与附件按顺序生成条目', () => {
    const items = eventsToTimeline([
      user('你好', {
        attachments: [{ file_id: 'f1', filename: 'a.pdf', size: 10 }],
      }),
    ])
    expect(items.map((item) => item.kind)).toEqual(['user', 'attachments'])
    const attachments = ofKind(items, 'attachments')[0] as AttachmentItem
    expect(attachments.role).toBe('user')
    expect(attachments.files[0]).toMatchObject({
      id: 'f1',
      filename: 'a.pdf',
      extension: 'pdf',
      size: 10,
    })
  })

  it('连续助手消息合并，终态消息并入前段结束合并且后续不并入', () => {
    const items = eventsToTimeline([
      user('问题'),
      assistant('第一段'),
      assistant('第二段'),
      assistant('终段', { is_final: true }),
      assistant('后续'),
    ])
    expect(ofKind(items, 'assistant').map((item: AssistantItem) => item.data.message)).toEqual([
      '第一段\n\n第二段\n\n终段',
      '后续',
    ])
    expect(ofKind(items, 'assistant')[0].data.is_final).toBe(true)
  })

  it('用户消息开启新一轮，切断上一轮助手合并', () => {
    const items = eventsToTimeline([
      user('第一问'),
      assistant('第一答'),
      user('第二问'),
      assistant('第二答一'),
      assistant('第二答二'),
    ])
    expect(ofKind(items, 'assistant').map((item: AssistantItem) => item.data.message)).toEqual([
      '第一答',
      '第二答一\n\n第二答二',
    ])
  })

  it('思考流式段合并到同一思考块，终态替换最后一条流式段', () => {
    const items = eventsToTimeline([
      user('问题'),
      assistant('思考A', { is_thinking: true, is_streaming: true }),
      assistant('思考B', { is_thinking: true, is_streaming: true }),
      assistant('思考终', { is_thinking: true, is_final: true }),
      assistant('答案', { is_final: true }),
    ])
    expect(items.map((item) => item.kind)).toEqual(['user', 'thought', 'assistant'])
    const thought = ofKind(items, 'thought')[0]
    expect(thought.data.map((msg) => msg.message)).toEqual(['思考A', '思考终'])
  })

  it('存储侧思考占位符直接丢弃', () => {
    const items = eventsToTimeline([
      user('问题'),
      assistant('（历史轮次思考占位）', { is_thinking: true }),
      assistant('答案'),
    ])
    expect(items.map((item) => item.kind)).toEqual(['user', 'assistant'])
  })

  it('无任何实际内容时心跳消息保留为助手条目', () => {
    const heartbeat = assistant('正在准备运行环境', {
      is_heartbeat: true,
      is_streaming: true,
    })
    expect(eventsToTimeline([heartbeat]).map((item) => item.kind)).toEqual(['assistant'])
  })

  it('存在实际内容时心跳消息被过滤', () => {
    const items = eventsToTimeline([
      user('问题'),
      assistant('正在准备运行环境', { is_heartbeat: true, is_streaming: true }),
      assistant('答案', { is_final: true }),
    ])
    expect(items.map((item) => item.kind)).toEqual(['user', 'assistant'])
  })

  it('步骤活跃时执行期说明收纳进步骤 notes，并去重、豁免 ask_user', () => {
    const items = eventsToTimeline([
      user('问题'),
      step({ id: 's1', status: 'running', title: '步骤一' }),
      assistant('任务已创建', { is_final: false }),
      assistant('任务已创建', { is_final: false }),
      assistant('请确认', { is_final: false, is_ask: true }),
    ])
    expect(items.map((item) => item.kind)).toEqual(['user', 'step', 'assistant'])
    const stepItem = ofKind(items, 'step')[0]
    expect(stepItem.data.notes).toEqual([{ text: '任务已创建', toolIndex: 0 }])
    expect(ofKind(items, 'assistant')[0].data.message).toBe('请确认')
  })

  it('无活跃步骤时执行期说明保留在主时间线', () => {
    const items = eventsToTimeline([
      user('问题'),
      assistant('需求确认', { is_final: false }),
    ])
    expect(ofKind(items, 'assistant').map((item) => item.data.message)).toEqual(['需求确认'])
  })

  it('新步骤与 plan 事件都会切断当前思考块', () => {
    const byStep = eventsToTimeline([
      user('问题'),
      step({ id: 's1', status: 'running' }),
      assistant('思考一', { is_thinking: true }),
      step({ id: 's2', status: 'running' }),
      assistant('思考二', { is_thinking: true }),
    ])
    expect(byStep.map((item) => item.kind)).toEqual([
      'user',
      'step',
      'thought',
      'step',
      'thought',
    ])

    const byPlan = eventsToTimeline([
      user('问题'),
      assistant('规划思考', { is_thinking: true }),
      plan({ steps: [{ id: 's1', status: 'pending', description: '一' }] }),
      assistant('执行思考', { is_thinking: true }),
    ])
    expect(byPlan.map((item) => item.kind)).toEqual(['user', 'thought', 'thought'])
  })
})

describe('eventsToTimeline 步骤与工具事件', () => {
  it('同一步骤更新保留既有 notes 与 tools，终态后工具独立出卡', () => {
    const items = eventsToTimeline([
      user('问题'),
      step({ id: 's1', status: 'running', title: '第一步', description: '原' }),
      tool({ name: 'shell', function: 'run', tool_call_id: 't1', status: 'running' }),
      assistant('中间说明', { is_final: false }),
      step({ id: 's1', status: 'completed', title: '第一步', description: '完成' }),
      tool({ name: 'shell', function: 'run', tool_call_id: 't2', status: 'called' }),
    ])
    expect(items.map((item) => item.kind)).toEqual(['user', 'step', 'tool'])
    const stepItem = ofKind(items, 'step')[0] as StepItem
    expect(stepItem.data).toMatchObject({ status: 'completed', description: '完成' })
    expect(stepItem.data.notes).toEqual([{ text: '中间说明', toolIndex: 1 }])
    expect(stepItem.tools.map((item) => item.tool_call_id)).toEqual(['t1'])
    expect(ofKind(items, 'tool')[0].data).toMatchObject({ tool_call_id: 't2' })
  })

  it('步骤内同 tool_call_id 更新：shell 流式累积 console，非流式完整替换', () => {
    const items = eventsToTimeline([
      user('问题'),
      step({ id: 's1', status: 'running' }),
      tool({
        name: 'shell', function: 'run', tool_call_id: 'c1', status: 'running',
        is_streaming: true, content: { console: ['a'] },
      }),
      tool({
        name: 'shell', function: 'run', tool_call_id: 'c1', status: 'running',
        is_streaming: true, content: { console: ['b'] },
      }),
      tool({
        name: 'shell', function: 'run', tool_call_id: 'c1', status: 'called',
        is_streaming: false, content: { console: ['final'] },
      }),
      tool({
        name: 'read_file', function: 'read', tool_call_id: 'c2', status: 'running',
        content: { text: 'old' },
      }),
      tool({
        name: 'read_file', function: 'read', tool_call_id: 'c2', status: 'called',
        content: { text: 'new' },
      }),
    ])
    const stepItem = ofKind(items, 'step')[0]
    expect(stepItem.tools).toHaveLength(2)
    expect(stepItem.tools[0].content).toEqual({ console: ['final'] })
    expect(stepItem.tools[1].content).toEqual({ text: 'new' })
  })

  it('独立工具同 tool_call_id 仅更新最后一个，无 id 时逐条追加', () => {
    const shellStream = eventsToTimeline([
      user('问题'),
      tool({
        name: 'shell', function: 'run', tool_call_id: 'c1', status: 'running',
        is_streaming: true, content: { console: ['a'] },
      }),
      tool({
        name: 'shell', function: 'run', tool_call_id: 'c1', status: 'running',
        is_streaming: true, content: { console: ['b'] },
      }),
    ])
    const tools = ofKind(shellStream, 'tool')
    expect(tools).toHaveLength(1)
    expect(tools[0].data.content).toEqual({ console: ['a', 'b'] })

    const noCallId = eventsToTimeline([
      user('问题'),
      tool({ name: 'shell', function: 'run', status: 'called' }),
      tool({ name: 'shell', function: 'run', status: 'called' }),
    ])
    expect(ofKind(noCallId, 'tool')).toHaveLength(2)
    expect(new Set(ofKind(noCallId, 'tool').map((item) => item.id)).size).toBe(2)
  })

  it('工具事件附带相对时间标签', () => {
    const nowSeconds = Math.floor(Date.now() / 1000)
    const items = eventsToTimeline([
      user('问题'),
      tool({ name: 'shell', function: 'run', status: 'called', timestamp: nowSeconds }),
    ])
    const toolItem = ofKind(items, 'tool')[0]
    expect(typeof toolItem.timeLabel).toBe('string')
    expect(toolItem.timeLabel).toBeTruthy()
  })

  it('步骤活跃时工具归属步骤卡片而非独立出卡', () => {
    const items = eventsToTimeline([
      step({ id: 's1', status: 'running' }),
      tool({ name: 'shell', function: 'run', status: 'called' }),
    ])
    expect(ofKind(items, 'tool')).toHaveLength(0)
    expect(ofKind(items, 'step')[0].tools).toHaveLength(1)
  })
})

describe('eventsToTimeline 技能与交付附件', () => {
  it('skill 事件与 get_skill_guide 成功调用汇总到用户气泡并去重', () => {
    const viaEvent = eventsToTimeline([
      user('问题'),
      skillEvent({ skills: ['技能A', '技能B', '技能A'] }),
    ])
    expect((ofKind(viaEvent, 'user')[0] as UserItem).usedSkills).toEqual(['技能A', '技能B'])

    const viaTool = eventsToTimeline([
      user('问题'),
      tool({
        name: 'skill', function: 'get_skill_guide', status: 'called',
        success: true, args: { skill_name: '技能C' },
      }),
    ])
    expect((ofKind(viaTool, 'user')[0] as UserItem).usedSkills).toEqual(['技能C'])
  })

  it('get_skill_guide 未完成或失败时不打技能标记', () => {
    const items = eventsToTimeline([
      user('问题'),
      tool({
        name: 'skill', function: 'get_skill_guide', status: 'called',
        success: false, args: { skill_name: '技能C' },
      }),
      tool({
        name: 'skill', function: 'get_skill_guide', status: 'running',
        args: { skill_name: '技能D' },
      }),
    ])
    expect((ofKind(items, 'user')[0] as UserItem).usedSkills).toBeUndefined()
  })

  it('旧载荷 skill 事件缺 skills 或尚无用户消息时不报错', () => {
    expect(eventsToTimeline([skillEvent({})])).toEqual([])
    const items = eventsToTimeline([user('问题'), skillEvent({})])
    expect((ofKind(items, 'user')[0] as UserItem).usedSkills).toBeUndefined()
  })

  it('skill_suggestion 给本轮最后一条助手消息打可提炼标记', () => {
    const items = eventsToTimeline([
      user('问题'),
      assistant('回答'),
      suggestionEvent({}),
    ])
    expect(ofKind(items, 'assistant')[0].suggestExtract).toBe(true)

    expect(eventsToTimeline([user('问题'), suggestionEvent({})]).map((i) => i.kind)).toEqual([
      'user',
    ])
  })

  it('local_open_file / local_upload_file 累计并在最终答案出卡，失败与重复忽略', () => {
    const items = eventsToTimeline([
      user('问题'),
      tool({
        name: 'file', function: 'local_open_file', status: 'called',
        success: true, args: { path: '/tmp/a.txt' },
      }),
      tool({
        name: 'file', function: 'local_open_file', status: 'called',
        success: true, args: { path: '/tmp/a.txt' },
      }),
      tool({
        name: 'file', function: 'local_open_file', status: 'called',
        success: false, args: { path: '/tmp/b.txt' },
      }),
      tool({
        name: 'file', function: 'local_open_file', status: 'running',
        args: { path: '/tmp/c.txt' },
      }),
      tool({
        name: 'file', function: 'local_upload_file', status: 'called',
        success: true, args: { path: '/home/ubuntu/report.pdf' },
      }),
      tool({
        name: 'file', function: 'local_upload_file', status: 'called',
        success: true, args: { path: '/home/ubuntu/other.pdf' },
      }),
      assistant('完成', {
        is_final: true,
        attachments: [
          { file_id: 'f1', filename: 'report.pdf', filepath: '/home/ubuntu/report.pdf' },
        ],
      }),
    ])
    expect(items.map((item) => item.kind)).toEqual([
      'user',
      'tool',
      'tool',
      'tool',
      'tool',
      'tool',
      'tool',
      'assistant',
      'attachments',
      'local_files',
      'uploaded_files',
    ])
    expect(ofKind(items, 'local_files')[0].files).toEqual([
      { path: '/tmp/a.txt', filename: 'a.txt' },
    ])
    expect(ofKind(items, 'uploaded_files')[0].files).toEqual([
      { path: '/home/ubuntu/other.pdf', filename: 'other.pdf' },
    ])
  })

  it('最终答案未携带附件时上传交付全部出卡', () => {
    const items = eventsToTimeline([
      user('问题'),
      tool({
        name: 'file', function: 'local_upload_file', status: 'called',
        success: true, args: { path: '/home/ubuntu/a.pdf' },
      }),
      assistant('完成', { is_final: true }),
    ])
    const uploaded = ofKind(items, 'uploaded_files')[0] as UploadedFilesItem
    expect(uploaded.files).toEqual([{ path: '/home/ubuntu/a.pdf', filename: 'a.pdf' }])
  })
})

describe('eventsToTimeline 错误事件与未知事件', () => {
  it('结构化错误生成卡片，动作按白名单最多三条，并跳过同文案助手消息', () => {
    const items = eventsToTimeline([
      user('问题'),
      errorEvent({
        error: '出错了',
        event_id: 'e1',
        created_at: 123,
        user_message: '用户可读',
        error_code: 'E1',
        retryable: true,
        hint: '检查网络',
        actions: [
          { action: 'retry_turn', label: '重试', target: '' },
          { action: 'unknown_action' },
          { action: 'copy_diagnostics', label: 123 },
          { action: 'new_session' },
          { action: 'resume_from_here' },
        ],
      }),
      assistant('用户可读', { is_final: true }),
    ])
    expect(items.map((item) => item.kind)).toEqual(['user', 'error'])
    const errorItem = ofKind(items, 'error')[0] as ErrorItem
    expect(errorItem).toMatchObject({
      resumeAnchor: 'e1',
      error: '出错了',
      userMessage: '用户可读',
      errorCode: 'E1',
      retryable: true,
      hint: '检查网络',
      timestamp: 123,
    })
    expect(errorItem.actions).toEqual([
      { action: 'retry_turn', label: '重试', target: undefined },
      { action: 'copy_diagnostics', label: undefined, target: undefined },
      { action: 'new_session', label: undefined, target: undefined },
    ])
  })

  it('旧载荷错误缺 hint/actions 时不登记卡片文案，保留助手消息', () => {
    const items = eventsToTimeline([
      user('问题'),
      errorEvent({ error: '出错了' }),
      assistant('出错了'),
    ])
    expect(items.map((item) => item.kind)).toEqual(['user', 'error', 'assistant'])
    const errorItem = ofKind(items, 'error')[0]
    expect(errorItem).toMatchObject({
      error: '出错了',
      retryable: false,
      userMessage: undefined,
      errorCode: undefined,
      hint: undefined,
      actions: undefined,
    })
  })

  it('错误事件以错误收场时仍输出本轮本机文件与上传附件卡片', () => {
    const items = eventsToTimeline([
      user('问题'),
      tool({
        name: 'file', function: 'local_open_file', status: 'called',
        success: true, args: { path: '/tmp/a.txt' },
      }),
      tool({
        name: 'file', function: 'local_upload_file', status: 'called',
        success: true, args: { path: '/home/ubuntu/b.pdf' },
      }),
      errorEvent({ error: '失败' }),
    ])
    expect(items.map((item) => item.kind)).toEqual([
      'user',
      'tool',
      'tool',
      'error',
      'local_files',
      'uploaded_files',
    ])
    expect((ofKind(items, 'local_files')[0] as LocalFilesItem).files).toEqual([
      { path: '/tmp/a.txt', filename: 'a.txt' },
    ])
    expect((ofKind(items, 'uploaded_files')[0] as UploadedFilesItem).files).toEqual([
      { path: '/home/ubuntu/b.pdf', filename: 'b.pdf' },
    ])
  })

  it('缺 error 字段的错误事件与未知/占位事件均被忽略', () => {
    const items = eventsToTimeline([
      user('问题'),
      errorEvent({ event_id: 'x' }),
      { type: 'title', data: { title: 't' } } as unknown as SSEEventData,
      { type: 'wait', data: {} } as unknown as SSEEventData,
      { type: 'done', data: {} } as unknown as SSEEventData,
      { type: 'mystery', data: { foo: 1 } } as unknown as SSEEventData,
    ])
    expect(items.map((item) => item.kind)).toEqual(['user'])
  })

  it('旧载荷步骤/工具/消息缺字段时按缺省值降级不抛错', () => {
    const items = eventsToTimeline([
      message({}),
      message({ role: 'user' }),
      step({ id: 's1' }),
      tool({}),
      assistant('最终'),
    ])
    // 缺 status 的步骤保持活跃，工具归属步骤，非终态说明收纳为步骤 notes
    expect(items.map((item) => item.kind)).toEqual(['user', 'step'])
    const stepItem = ofKind(items, 'step')[0]
    expect(stepItem.tools).toHaveLength(1)
    expect(stepItem.data.notes).toEqual([{ text: '最终', toolIndex: 1 }])
  })

  it('事件顺序按输入顺序保留', () => {
    const items = eventsToTimeline([
      user('问题'),
      step({ id: 's1', status: 'running' }),
      tool({ name: 'shell', function: 'run', tool_call_id: 'c1', status: 'called' }),
      step({ id: 's1', status: 'completed' }),
      assistant('完成', { is_final: true }),
    ])
    expect(items.map((item) => item.kind)).toEqual(['user', 'step', 'assistant'])
  })
})

describe('getLatestPlanFromEvents 计划步骤合并', () => {
  it('取最新 plan 合并后续 step 状态，缺 description 时保留原值', () => {
    const steps = getLatestPlanFromEvents([
      plan({ steps: [{ id: '1', description: '旧', status: 'pending' }] }),
      step({ id: '2', description: '二', status: 'pending' }),
      plan({
        steps: [
          { id: '1', description: '一', status: 'pending' },
          { id: '2', description: '二', status: 'pending' },
        ],
      }),
      step({ id: '1', status: 'running', description: '一改' }),
      step({ id: '2', status: 'completed' }),
    ])
    expect(steps).toEqual([
      { id: '1', description: '一改', status: 'running' },
      { id: '2', description: '二', status: 'completed' },
    ])
  })

  it('同 id 重复步骤保留最后出现者', () => {
    const steps = getLatestPlanFromEvents([
      plan({
        steps: [
          { id: '1', description: '旧', status: 'completed' },
          { id: '1', description: '新', status: 'running' },
        ],
      }),
    ])
    expect(steps).toEqual([{ id: '1', description: '新', status: 'running' }])
  })

  it('深拷贝计划步骤，不修改原始事件数据', () => {
    const original = { id: '1', description: '一', status: 'pending' }
    const events = [plan({ steps: [original] }), step({ id: '1', status: 'completed' })]
    expect(getLatestPlanFromEvents(events)).toEqual([
      { id: '1', description: '一', status: 'completed' },
    ])
    expect(original.status).toBe('pending')
  })

  it('无 plan、空 steps 或旧载荷缺 steps 时返回空数组', () => {
    expect(getLatestPlanFromEvents([user('问题')])).toEqual([])
    expect(getLatestPlanFromEvents([plan({ steps: [] })])).toEqual([])
    expect(getLatestPlanFromEvents([plan({})])).toEqual([])
  })
})
