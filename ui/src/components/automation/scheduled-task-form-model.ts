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

import type { MessageKey } from '@/i18n/types'
import type {
  CreateScheduledTaskParams,
  ScheduleType,
  ScheduledTask,
  TaskExecutionEnv,
} from '@/lib/api/types'

/**
 * 定时任务表单状态
 *
 * 与弹窗内受控输入一一对应, 提交时由校验与参数构造纯函数转换为请求载荷
 */
export type ScheduledTaskFormState = Readonly<{
  name: string
  message: string
  scheduleType: ScheduleType
  timeOfDay: string
  weekdays: number[]
  dayOfMonth: number
  runAt: string
  cronExpression: string
  executionEnv: TaskExecutionEnv
  enabled: boolean
  webhookDirectSessionId: string
  quietHoursStart: string
  quietHoursEnd: string
  allowedCidrs: string
  mcpServerName: string
  mcpEventMethods: string
  mcpEventKeyword: string
  routineId: string
  attachments: string[]
}>

/**
 * 生成新建模式下的表单初始值
 *
 * Returns:
 *   全新的表单状态对象与数组, 避免多次重置共用同一引用
 */
export function createEmptyScheduledTaskForm(): ScheduledTaskFormState {
  return {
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
  }
}

/**
 * 将后端定时任务映射为表单初始值
 *
 * Args:
 *   task: 正在编辑的定时任务
 *
 * Returns:
 *   可直接填充受控输入的表单状态
 */
export function scheduledTaskFormFromTask(task: ScheduledTask): ScheduledTaskFormState {
  return {
    name: task.name,
    message: task.message,
    scheduleType: task.schedule_type,
    timeOfDay: task.time_of_day || '09:00',
    weekdays: task.weekdays || [],
    dayOfMonth: task.day_of_month || 1,
    runAt: task.run_at ? task.run_at.slice(0, 16) : '',
    cronExpression: task.cron_expression || '0 9 * * *',
    executionEnv: task.execution_env || 'auto',
    enabled: task.enabled,
    webhookDirectSessionId: task.webhook_direct_session_id || '',
    quietHoursStart: task.quiet_hours_start || '',
    quietHoursEnd: task.quiet_hours_end || '',
    allowedCidrs: (task.webhook_allowed_cidrs || []).join(', '),
    mcpServerName: task.mcp_server_name || '',
    mcpEventMethods: (task.mcp_event_methods || []).join(', '),
    mcpEventKeyword: task.mcp_event_keyword || '',
    routineId: task.routine_id || '',
    attachments: task.attachments || [],
  }
}

/**
 * 校验定时任务表单必填项
 *
 * 校验顺序即提交时的报错优先级: 名称 → 指令 → 调度策略字段 → 静默时段成对约束
 *
 * Args:
 *   form: 当前表单状态
 *
 * Returns:
 *   首个校验失败的 i18n 文案 key; 全部通过返回 null
 */
export function validateScheduledTaskForm(form: ScheduledTaskFormState): MessageKey | null {
  if (!form.name.trim()) return 'automation.form.nameRequired'
  if (!form.message.trim()) return 'automation.form.messageRequired'
  // 调度策略必填字段前端校验(与后端_validate_schedule_fields对齐, 提前拦截减少无效请求)
  if (form.scheduleType === 'once' && !form.runAt) return 'automation.form.onceTimeRequired'
  if (form.scheduleType === 'weekly' && form.weekdays.length === 0) return 'automation.form.weeklyRequired'
  if (form.scheduleType === 'cron' && !form.cronExpression.trim()) return 'automation.form.cronRequired'
  if (form.scheduleType === 'mcp_event' && !form.mcpServerName.trim()) {
    return 'automation.form.mcpServerRequired'
  }
  if (!!form.quietHoursStart.trim() !== !!form.quietHoursEnd.trim()) {
    return 'automation.form.quietHoursRequired'
  }
  return null
}

/**
 * 去除首尾空白, 空串转为 null
 */
function trimOrNull(value: string): string | null {
  const trimmed = value.trim()
  return trimmed || null
}

/**
 * 逗号分隔输入解析为去空白的字符串列表
 */
function splitCsv(value: string): string[] {
  return value.split(',').map((item) => item.trim()).filter(Boolean)
}

/**
 * 由表单状态构造创建/更新定时任务请求参数
 *
 * Args:
 *   form: 已通过必填校验的表单状态
 *
 * Returns:
 *   与后端契约对齐的请求载荷
 */
export function buildScheduledTaskParams(form: ScheduledTaskFormState): CreateScheduledTaskParams {
  // 事件类型(无时间排程): webhook=外部HTTP事件, mcp_event=MCP服务端推送
  const isEvent = form.scheduleType === 'webhook' || form.scheduleType === 'mcp_event'
  return {
    name: form.name.trim(),
    message: form.message.trim(),
    attachments: form.attachments,
    schedule_type: form.scheduleType,
    time_of_day: form.timeOfDay,
    weekdays: form.scheduleType === 'weekly' ? form.weekdays : [],
    day_of_month: form.scheduleType === 'monthly' ? form.dayOfMonth : null,
    // runAt来自datetime-local输入(格式YYYY-MM-DDTHH:MM, 无时区后缀)
    // 后端task_scheduler._build_trigger期望naive datetime(任务时区本地时间),
    // 通过tz.localize()转为aware。若发送toISOString()(UTC+Z后缀)会导致
    // Pydantic解析为aware datetime, tz.localize()二次赋时区报错。
    run_at: form.scheduleType === 'once' && form.runAt ? form.runAt : null,
    cron_expression: form.scheduleType === 'cron' ? form.cronExpression : null,
    execution_env: form.executionEnv,
    enabled: form.enabled,
    webhook_direct_session_id: isEvent ? trimOrNull(form.webhookDirectSessionId) : null,
    // Q4事件过滤: 静默时段对两类事件均生效;来源白名单仅webhook需要
    quiet_hours_start: isEvent ? trimOrNull(form.quietHoursStart) : null,
    quiet_hours_end: isEvent ? trimOrNull(form.quietHoursEnd) : null,
    webhook_allowed_cidrs: form.scheduleType === 'webhook' ? splitCsv(form.allowedCidrs) : [],
    // Q4 MCP事件订阅: 服务名必填, 方法与关键词留空=不过滤
    mcp_server_name: form.scheduleType === 'mcp_event' ? trimOrNull(form.mcpServerName) : null,
    mcp_event_methods: form.scheduleType === 'mcp_event' ? splitCsv(form.mcpEventMethods) : [],
    mcp_event_keyword: form.scheduleType === 'mcp_event' ? trimOrNull(form.mcpEventKeyword) : null,
    routine_id: form.routineId || null,
  }
}
