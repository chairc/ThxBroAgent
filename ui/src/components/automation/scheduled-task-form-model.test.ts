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
import type { ScheduledTask } from '@/lib/api/types'
import {
  buildScheduledTaskParams,
  createEmptyScheduledTaskForm,
  scheduledTaskFormFromTask,
  validateScheduledTaskForm,
  type ScheduledTaskFormState,
} from './scheduled-task-form-model'

/** 构造定时任务测试数据 */
function makeTask(overrides: Partial<ScheduledTask> = {}): ScheduledTask {
  return {
    task_id: 'task-1',
    name: '每日巡检',
    message: '检查服务状态',
    attachments: ['file-1'],
    schedule_type: 'daily',
    time_of_day: '09:30',
    weekdays: [0, 2],
    day_of_month: 15,
    run_at: '2026-12-30T09:00:00+08:00',
    cron_expression: '0 9 * * *',
    timezone: 'Asia/Shanghai',
    execution_env: 'auto',
    enabled: true,
    webhook_secret: null,
    webhook_url: null,
    webhook_direct_session_id: null,
    quiet_hours_start: null,
    quiet_hours_end: null,
    webhook_allowed_cidrs: [],
    mcp_server_name: null,
    mcp_event_methods: [],
    mcp_event_keyword: null,
    routine_id: null,
    next_run_at: null,
    last_run_at: null,
    created_at: null,
    updated_at: null,
    ...overrides,
  }
}

/** 构造已通过必填校验的表单状态 */
function makeForm(overrides: Partial<ScheduledTaskFormState> = {}): ScheduledTaskFormState {
  return {
    ...createEmptyScheduledTaskForm(),
    name: '每日巡检',
    message: '检查服务状态',
    scheduleType: 'daily',
    runAt: '2026-12-30T09:00',
    ...overrides,
  }
}

describe('createEmptyScheduledTaskForm', () => {
  it('返回与改造前一致的默认值', () => {
    expect(createEmptyScheduledTaskForm()).toEqual({
      name: '',
      message: '',
      scheduleType: 'once',
      timeOfDay: '09:00',
      weekdays: [],
      dayOfMonth: 1,
      runAt: '',
      cronExpression: '0 9 * * *',
      executionEnv: 'auto',
      enabled: true,
      webhookDirectSessionId: '',
      quietHoursStart: '',
      quietHoursEnd: '',
      allowedCidrs: '',
      mcpServerName: '',
      mcpEventMethods: '',
      mcpEventKeyword: '',
      routineId: '',
      attachments: [],
    })
  })

  it('每次调用返回独立的数组引用', () => {
    const first = createEmptyScheduledTaskForm()
    const second = createEmptyScheduledTaskForm()
    expect(first.weekdays).not.toBe(second.weekdays)
    expect(first.attachments).not.toBe(second.attachments)
  })
})

describe('scheduledTaskFormFromTask', () => {
  it('完整映射任务字段并截断 run_at 到分钟', () => {
    const form = scheduledTaskFormFromTask(
      makeTask({
        schedule_type: 'weekly',
        run_at: '2026-12-30T09:00:00+08:00',
        execution_env: 'local_node',
        enabled: false,
        webhook_direct_session_id: 'session-9',
        quiet_hours_start: '22:00',
        quiet_hours_end: '07:00',
        webhook_allowed_cidrs: ['10.0.0.0/8', '192.168.0.0/16'],
        mcp_server_name: 'calendar',
        mcp_event_methods: ['created', 'updated'],
        mcp_event_keyword: '周会',
        routine_id: 'routine-1',
        attachments: ['file-1', 'file-2'],
      }),
    )

    expect(form).toEqual({
      name: '每日巡检',
      message: '检查服务状态',
      scheduleType: 'weekly',
      timeOfDay: '09:30',
      weekdays: [0, 2],
      dayOfMonth: 15,
      runAt: '2026-12-30T09:00',
      cronExpression: '0 9 * * *',
      executionEnv: 'local_node',
      enabled: false,
      webhookDirectSessionId: 'session-9',
      quietHoursStart: '22:00',
      quietHoursEnd: '07:00',
      allowedCidrs: '10.0.0.0/8, 192.168.0.0/16',
      mcpServerName: 'calendar',
      mcpEventMethods: 'created, updated',
      mcpEventKeyword: '周会',
      routineId: 'routine-1',
      attachments: ['file-1', 'file-2'],
    })
  })

  it('可空字段缺失时回落到新建默认值', () => {
    const form = scheduledTaskFormFromTask(
      makeTask({
        time_of_day: '',
        weekdays: [],
        day_of_month: null,
        run_at: null,
        cron_expression: null,
        execution_env: '',
        webhook_direct_session_id: null,
        quiet_hours_start: null,
        quiet_hours_end: null,
        webhook_allowed_cidrs: [],
        mcp_server_name: null,
        mcp_event_methods: [],
        mcp_event_keyword: null,
        routine_id: null,
        attachments: [],
      }),
    )

    expect(form.timeOfDay).toBe('09:00')
    expect(form.weekdays).toEqual([])
    expect(form.dayOfMonth).toBe(1)
    expect(form.runAt).toBe('')
    expect(form.cronExpression).toBe('0 9 * * *')
    expect(form.executionEnv).toBe('auto')
    expect(form.webhookDirectSessionId).toBe('')
    expect(form.quietHoursStart).toBe('')
    expect(form.quietHoursEnd).toBe('')
    expect(form.allowedCidrs).toBe('')
    expect(form.mcpServerName).toBe('')
    expect(form.mcpEventMethods).toBe('')
    expect(form.mcpEventKeyword).toBe('')
    expect(form.routineId).toBe('')
    expect(form.attachments).toEqual([])
  })
})

describe('validateScheduledTaskForm', () => {
  it('全部必填项通过时返回 null', () => {
    expect(validateScheduledTaskForm(makeForm())).toBeNull()
  })

  it('名称为空白时优先报名称必填', () => {
    expect(
      validateScheduledTaskForm(makeForm({ name: '   ', message: '', scheduleType: 'once', runAt: '' })),
    ).toBe('automation.form.nameRequired')
  })

  it('指令为空白时在名称之后报错', () => {
    expect(
      validateScheduledTaskForm(makeForm({ message: '  ', scheduleType: 'once', runAt: '' })),
    ).toBe('automation.form.messageRequired')
  })

  it('once 缺少执行时间时报错且先于静默时段校验', () => {
    expect(
      validateScheduledTaskForm(
        makeForm({ scheduleType: 'once', runAt: '', quietHoursStart: '22:00' }),
      ),
    ).toBe('automation.form.onceTimeRequired')
  })

  it('weekly 未选星期时报错', () => {
    expect(validateScheduledTaskForm(makeForm({ scheduleType: 'weekly', weekdays: [] }))).toBe(
      'automation.form.weeklyRequired',
    )
  })

  it('cron 表达式为空白时报错', () => {
    expect(
      validateScheduledTaskForm(makeForm({ scheduleType: 'cron', cronExpression: '   ' })),
    ).toBe('automation.form.cronRequired')
  })

  it('mcp_event 缺少服务名时报错且先于静默时段校验', () => {
    expect(
      validateScheduledTaskForm(
        makeForm({ scheduleType: 'mcp_event', mcpServerName: ' ', quietHoursEnd: '07:00' }),
      ),
    ).toBe('automation.form.mcpServerRequired')
  })

  it('静默时段只填开始时间时报错', () => {
    expect(
      validateScheduledTaskForm(
        makeForm({ scheduleType: 'webhook', quietHoursStart: '22:00', quietHoursEnd: '' }),
      ),
    ).toBe('automation.form.quietHoursRequired')
  })

  it('静默时段只填结束时间时报错', () => {
    expect(
      validateScheduledTaskForm(
        makeForm({ scheduleType: 'webhook', quietHoursStart: '', quietHoursEnd: '07:00' }),
      ),
    ).toBe('automation.form.quietHoursRequired')
  })

  it('静默时段成对留空或成对填写时通过', () => {
    const base = { scheduleType: 'webhook' as const }
    expect(validateScheduledTaskForm(makeForm(base))).toBeNull()
    expect(
      validateScheduledTaskForm(
        makeForm({ ...base, quietHoursStart: '22:00', quietHoursEnd: '07:00' }),
      ),
    ).toBeNull()
  })
})

describe('buildScheduledTaskParams', () => {
  it('裁剪名称与指令并透传通用字段', () => {
    const form = makeForm({
      name: '  每日巡检  ',
      message: '  检查服务状态  ',
      attachments: ['file-1'],
      timeOfDay: '09:30',
      executionEnv: 'local_node',
      enabled: false,
      routineId: 'routine-1',
    })

    const params = buildScheduledTaskParams(form)

    expect(params.name).toBe('每日巡检')
    expect(params.message).toBe('检查服务状态')
    expect(params.attachments).toEqual(['file-1'])
    expect(params.time_of_day).toBe('09:30')
    expect(params.execution_env).toBe('local_node')
    expect(params.enabled).toBe(false)
    expect(params.routine_id).toBe('routine-1')
  })

  it('weekly 透传星期, 其他类型忽略星期与日期', () => {
    const weekly = buildScheduledTaskParams(
      makeForm({ scheduleType: 'weekly', weekdays: [0, 2], dayOfMonth: 15 }),
    )
    expect(weekly.weekdays).toEqual([0, 2])
    expect(weekly.day_of_month).toBeNull()

    const monthly = buildScheduledTaskParams(
      makeForm({ scheduleType: 'monthly', weekdays: [0, 2], dayOfMonth: 15 }),
    )
    expect(monthly.weekdays).toEqual([])
    expect(monthly.day_of_month).toBe(15)
  })

  it('once 原样透传本地时间字符串, cron 透传表达式', () => {
    const once = buildScheduledTaskParams(
      makeForm({ scheduleType: 'once', runAt: '2026-12-30T09:00' }),
    )
    expect(once.run_at).toBe('2026-12-30T09:00')
    expect(once.cron_expression).toBeNull()

    expect(buildScheduledTaskParams(makeForm({ scheduleType: 'once', runAt: '' })).run_at).toBeNull()

    const cron = buildScheduledTaskParams(
      makeForm({ scheduleType: 'cron', cronExpression: '*/5 * * * *' }),
    )
    expect(cron.cron_expression).toBe('*/5 * * * *')
    expect(cron.run_at).toBeNull()
  })

  it('webhook 组装直通会话、静默时段与 CIDR 白名单', () => {
    const params = buildScheduledTaskParams(
      makeForm({
        scheduleType: 'webhook',
        webhookDirectSessionId: '  session-9  ',
        quietHoursStart: ' 22:00 ',
        quietHoursEnd: ' 07:00 ',
        allowedCidrs: ' 10.0.0.0/8 ,, 192.168.0.0/16 , ',
      }),
    )

    expect(params.webhook_direct_session_id).toBe('session-9')
    expect(params.quiet_hours_start).toBe('22:00')
    expect(params.quiet_hours_end).toBe('07:00')
    expect(params.webhook_allowed_cidrs).toEqual(['10.0.0.0/8', '192.168.0.0/16'])
    expect(params.mcp_server_name).toBeNull()
    expect(params.mcp_event_methods).toEqual([])
    expect(params.mcp_event_keyword).toBeNull()
  })

  it('webhook 空白的直通会话与静默时段转为 null', () => {
    const params = buildScheduledTaskParams(
      makeForm({
        scheduleType: 'webhook',
        webhookDirectSessionId: '   ',
        quietHoursStart: ' ',
        quietHoursEnd: ' ',
      }),
    )

    expect(params.webhook_direct_session_id).toBeNull()
    expect(params.quiet_hours_start).toBeNull()
    expect(params.quiet_hours_end).toBeNull()
  })

  it('mcp_event 组装服务名、方法与关键词并忽略 CIDR 白名单', () => {
    const params = buildScheduledTaskParams(
      makeForm({
        scheduleType: 'mcp_event',
        mcpServerName: ' calendar ',
        mcpEventMethods: ' created , updated , ',
        mcpEventKeyword: ' 周会 ',
        webhookDirectSessionId: 'session-9',
        quietHoursStart: '22:00',
        quietHoursEnd: '07:00',
        allowedCidrs: '10.0.0.0/8',
      }),
    )

    expect(params.mcp_server_name).toBe('calendar')
    expect(params.mcp_event_methods).toEqual(['created', 'updated'])
    expect(params.mcp_event_keyword).toBe('周会')
    expect(params.webhook_allowed_cidrs).toEqual([])
    expect(params.webhook_direct_session_id).toBe('session-9')
    expect(params.quiet_hours_start).toBe('22:00')
    expect(params.quiet_hours_end).toBe('07:00')
  })

  it('非事件类型忽略事件配置字段', () => {
    const params = buildScheduledTaskParams(
      makeForm({
        scheduleType: 'daily',
        webhookDirectSessionId: 'session-9',
        quietHoursStart: '22:00',
        quietHoursEnd: '07:00',
        allowedCidrs: '10.0.0.0/8',
        mcpServerName: 'calendar',
        mcpEventMethods: 'created',
        mcpEventKeyword: '周会',
      }),
    )

    expect(params.webhook_direct_session_id).toBeNull()
    expect(params.quiet_hours_start).toBeNull()
    expect(params.quiet_hours_end).toBeNull()
    expect(params.webhook_allowed_cidrs).toEqual([])
    expect(params.mcp_server_name).toBeNull()
    expect(params.mcp_event_methods).toEqual([])
    expect(params.mcp_event_keyword).toBeNull()
  })

  it('未绑定例程时 routine_id 为 null', () => {
    expect(buildScheduledTaskParams(makeForm({ routineId: '' })).routine_id).toBeNull()
  })
})
