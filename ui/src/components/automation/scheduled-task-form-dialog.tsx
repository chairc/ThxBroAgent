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

'use client'

import { useState, useEffect, useRef } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { toast } from 'sonner'
import { scheduledTaskApi, routineApi } from '@/lib/api'
import type { ScheduledTask, ScheduleType, TaskExecutionEnv, CreateScheduledTaskParams, Routine } from '@/lib/api/types'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { AttachmentUploader } from './attachment-uploader'

const WEEKDAY_OPTIONS: { value: number; key: MessageKey }[] = [
  { value: 0, key: 'common.weekday.mon' },
  { value: 1, key: 'common.weekday.tue' },
  { value: 2, key: 'common.weekday.wed' },
  { value: 3, key: 'common.weekday.thu' },
  { value: 4, key: 'common.weekday.fri' },
  { value: 5, key: 'common.weekday.sat' },
  { value: 6, key: 'common.weekday.sun' },
]

const SCHEDULE_TYPES: { value: ScheduleType; key: MessageKey }[] = [
  { value: 'once', key: 'automation.form.scheduleType.once' },
  { value: 'daily', key: 'automation.form.scheduleType.daily' },
  { value: 'weekly', key: 'automation.form.scheduleType.weekly' },
  { value: 'monthly', key: 'automation.form.scheduleType.monthly' },
  { value: 'cron', key: 'automation.form.scheduleType.cron' },
  { value: 'webhook', key: 'automation.form.scheduleType.webhook' },
  { value: 'mcp_event', key: 'automation.form.scheduleType.mcpEvent' },
]

const EXECUTION_ENVS: { value: TaskExecutionEnv; key: MessageKey }[] = [
  { value: 'auto', key: 'automation.form.execEnv.auto' },
  { value: 'local_node', key: 'automation.form.execEnv.localNode' },
]

type ScheduledTaskFormDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  editingTask: ScheduledTask | null
  onSuccess: () => void
}>

/**
 * 定时任务新建/编辑对话框
 *
 * 频率下拉联动条件字段: weekly→星期多选, monthly→日期, cron→表达式
 */
export function ScheduledTaskFormDialog({
  open,
  onOpenChange,
  editingTask,
  onSuccess,
}: ScheduledTaskFormDialogProps) {
  const { t } = useI18n()
  const [name, setName] = useState('')
  const [message, setMessage] = useState('')
  const [scheduleType, setScheduleType] = useState<ScheduleType>('once')
  const [timeOfDay, setTimeOfDay] = useState('09:00')
  const [weekdays, setWeekdays] = useState<number[]>([])
  const [dayOfMonth, setDayOfMonth] = useState<number>(1)
  const [runAt, setRunAt] = useState('')
  const [cronExpression, setCronExpression] = useState('0 9 * * *')
  const [executionEnv, setExecutionEnv] = useState<TaskExecutionEnv>('auto')
  const [enabled, setEnabled] = useState(true)
  const [webhookDirectSessionId, setWebhookDirectSessionId] = useState('')
  const [quietHoursStart, setQuietHoursStart] = useState('')
  const [quietHoursEnd, setQuietHoursEnd] = useState('')
  const [allowedCidrs, setAllowedCidrs] = useState('')
  const [mcpServerName, setMcpServerName] = useState('')
  const [mcpEventMethods, setMcpEventMethods] = useState('')
  const [mcpEventKeyword, setMcpEventKeyword] = useState('')
  const [routineId, setRoutineId] = useState('')
  const [routines, setRoutines] = useState<Routine[]>([])
  const [attachments, setAttachments] = useState<string[]>([])
  const [submitting, setSubmitting] = useState(false)
  const messageRef = useRef<HTMLTextAreaElement>(null)
  // 事件类型(无时间排程): webhook=外部HTTP事件, mcp_event=MCP服务端推送
  const isEvent = scheduleType === 'webhook' || scheduleType === 'mcp_event'
  const selectedRoutine = routines.find((routine) => routine.routine_id === routineId)
  const selectedRoutineLabel = selectedRoutine
    ? `${selectedRoutine.name}${
        selectedRoutine.slots.length > 0
          ? t('automation.form.routineSlots', { count: selectedRoutine.slots.length })
          : ''
      }`
    : t('automation.form.routineNone')

  /** 自适应高度: 内容驱动高度增长, 上限200px超出滚动 */
  const adjustTextareaHeight = () => {
    const el = messageRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`
  }

  // 值变化时重算高度(编辑模式填充/清空等场景)
  useEffect(() => {
    adjustTextareaHeight()
  }, [message])

  // 编辑模式时填充表单: 渲染期比较上一次的入参, 不用 effect 同步
  // 初值为 undefined 哨兵: 首次渲染也执行一次填充, 与改造前 effect 挂载即运行一致
  const [prevEditingTask, setPrevEditingTask] = useState<ScheduledTask | null | undefined>(undefined)
  const [prevOpen, setPrevOpen] = useState<boolean | undefined>(undefined)
  if (editingTask !== prevEditingTask || open !== prevOpen) {
    setPrevEditingTask(editingTask)
    setPrevOpen(open)
    if (editingTask) {
      setName(editingTask.name)
      setMessage(editingTask.message)
      setScheduleType(editingTask.schedule_type)
      setTimeOfDay(editingTask.time_of_day || '09:00')
      setWeekdays(editingTask.weekdays || [])
      setDayOfMonth(editingTask.day_of_month || 1)
      setRunAt(editingTask.run_at ? editingTask.run_at.slice(0, 16) : '')
      setCronExpression(editingTask.cron_expression || '0 9 * * *')
      setExecutionEnv(editingTask.execution_env || 'auto')
      setEnabled(editingTask.enabled)
      setWebhookDirectSessionId(editingTask.webhook_direct_session_id || '')
      setQuietHoursStart(editingTask.quiet_hours_start || '')
      setQuietHoursEnd(editingTask.quiet_hours_end || '')
      setAllowedCidrs((editingTask.webhook_allowed_cidrs || []).join(', '))
      setMcpServerName(editingTask.mcp_server_name || '')
      setMcpEventMethods((editingTask.mcp_event_methods || []).join(', '))
      setMcpEventKeyword(editingTask.mcp_event_keyword || '')
      setRoutineId(editingTask.routine_id || '')
      setAttachments(editingTask.attachments || [])
    } else {
      // 新建模式重置
      setName('')
      setMessage('')
      setScheduleType('once')
      setTimeOfDay('09:00')
      setWeekdays([])
      setDayOfMonth(1)
      setRunAt('')
      setCronExpression('0 9 * * *')
      setExecutionEnv('auto')
      setEnabled(true)
      setWebhookDirectSessionId('')
      setQuietHoursStart('')
      setQuietHoursEnd('')
      setAllowedCidrs('')
      setMcpServerName('')
      setMcpEventMethods('')
      setMcpEventKeyword('')
      setRoutineId('')
      setAttachments([])
    }
  }

  // Q5例程绑定选项: 弹窗打开时加载本人启用的例程(失败静默, 不阻断表单)
  useEffect(() => {
    if (!open) return
    routineApi.list().then((data) => {
      setRoutines((data.routines || []).filter((r) => r.enabled))
    }).catch(() => setRoutines([]))
  }, [open])

  const toggleWeekday = (day: number) => {
    setWeekdays((prev) =>
      prev.includes(day) ? prev.filter((d) => d !== day) : [...prev, day].sort(),
    )
  }

  const handleSubmit = async () => {
    if (!name.trim()) {
      toast.error(t('automation.form.nameRequired'))
      return
    }
    if (!message.trim()) {
      toast.error(t('automation.form.messageRequired'))
      return
    }
    // 调度策略必填字段前端校验(与后端_validate_schedule_fields对齐, 提前拦截减少无效请求)
    if (scheduleType === 'once' && !runAt) {
      toast.error(t('automation.form.onceTimeRequired'))
      return
    }
    if (scheduleType === 'weekly' && weekdays.length === 0) {
      toast.error(t('automation.form.weeklyRequired'))
      return
    }
    if (scheduleType === 'cron' && !cronExpression.trim()) {
      toast.error(t('automation.form.cronRequired'))
      return
    }
    if (scheduleType === 'mcp_event' && !mcpServerName.trim()) {
      toast.error(t('automation.form.mcpServerRequired'))
      return
    }
    if (!!quietHoursStart.trim() !== !!quietHoursEnd.trim()) {
      toast.error(t('automation.form.quietHoursRequired'))
      return
    }

    setSubmitting(true)
    try {
      const params: CreateScheduledTaskParams = {
        name: name.trim(),
        message: message.trim(),
        attachments,
        schedule_type: scheduleType,
        time_of_day: timeOfDay,
        weekdays: scheduleType === 'weekly' ? weekdays : [],
        day_of_month: scheduleType === 'monthly' ? dayOfMonth : null,
        // runAt来自datetime-local输入(格式YYYY-MM-DDTHH:MM, 无时区后缀)
        // 后端task_scheduler._build_trigger期望naive datetime(任务时区本地时间),
        // 通过tz.localize()转为aware。若发送toISOString()(UTC+Z后缀)会导致
        // Pydantic解析为aware datetime, tz.localize()二次赋时区报错。
        run_at: scheduleType === 'once' && runAt ? runAt : null,
        cron_expression: scheduleType === 'cron' ? cronExpression : null,
        execution_env: executionEnv,
        enabled,
        webhook_direct_session_id: isEvent ? webhookDirectSessionId.trim() || null : null,
        // Q4事件过滤: 静默时段对两类事件均生效;来源白名单仅webhook需要
        quiet_hours_start: isEvent ? quietHoursStart.trim() || null : null,
        quiet_hours_end: isEvent ? quietHoursEnd.trim() || null : null,
        webhook_allowed_cidrs:
          scheduleType === 'webhook'
            ? allowedCidrs.split(',').map((s) => s.trim()).filter(Boolean)
            : [],
        // Q4 MCP事件订阅: 服务名必填, 方法与关键词留空=不过滤
        mcp_server_name: scheduleType === 'mcp_event' ? mcpServerName.trim() || null : null,
        mcp_event_methods:
          scheduleType === 'mcp_event'
            ? mcpEventMethods.split(',').map((s) => s.trim()).filter(Boolean)
            : [],
        mcp_event_keyword:
          scheduleType === 'mcp_event' ? mcpEventKeyword.trim() || null : null,
        routine_id: routineId || null,
      }

      if (editingTask) {
        await scheduledTaskApi.update(editingTask.task_id, params)
        toast.success(t('automation.form.updateSuccess'))
      } else {
        await scheduledTaskApi.create(params)
        toast.success(t('automation.form.createSuccess'))
      }
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('automation.common.operationFailed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-[560px] max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{editingTask ? t('automation.form.editTitle') : t('automation.form.createTitle')}</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-2">
          {/* 任务名称 */}
          <div className="space-y-1.5">
            <Label>{t('automation.form.name')}</Label>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t('automation.form.namePlaceholder')}
              maxLength={50}
            />
          </div>

          {/* 触发时间 */}
          <div className="space-y-1.5">
            <Label>{t('automation.form.scheduleType')}</Label>
            <div className="flex gap-2 flex-wrap items-center">
              <Select
                value={scheduleType}
                onValueChange={(value) => setScheduleType(value as ScheduleType)}
                className="w-auto shrink-0"
              >
                <SelectTrigger className="h-9">
                  <SelectValue
                    placeholder={t(
                      SCHEDULE_TYPES.find((option) => option.value === scheduleType)?.key ??
                        'automation.form.scheduleType.once',
                    )}
                  />
                </SelectTrigger>
                <SelectContent>
                  {SCHEDULE_TYPES.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {t(option.key)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              {scheduleType === 'once' && (
                <Input
                  type="datetime-local"
                  value={runAt}
                  onChange={(e) => setRunAt(e.target.value)}
                  className="w-[200px]"
                />
              )}

              {(scheduleType === 'daily' || scheduleType === 'weekly' || scheduleType === 'monthly') && (
                <Input
                  type="time"
                  value={timeOfDay}
                  onChange={(e) => setTimeOfDay(e.target.value)}
                  className="w-[120px]"
                />
              )}

              {scheduleType === 'monthly' && (
                <Select
                  value={String(dayOfMonth)}
                  onValueChange={(value) => setDayOfMonth(Number(value))}
                  className="w-auto shrink-0"
                >
                  <SelectTrigger className="h-9">
                    <SelectValue placeholder={t('automation.form.dayOption', { day: dayOfMonth })} />
                  </SelectTrigger>
                  <SelectContent>
                    {Array.from({ length: 31 }, (_, i) => i + 1).map((d) => (
                      <SelectItem key={d} value={String(d)}>
                        {t('automation.form.dayOption', { day: d })}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}

              {scheduleType === 'cron' && (
                <Input
                  value={cronExpression}
                  onChange={(e) => setCronExpression(e.target.value)}
                  placeholder="*/5 * * * *"
                  className="w-[180px]"
                />
              )}
            </div>

            {/* weekly星期多选 */}
            {scheduleType === 'weekly' && (
              <div className="flex gap-1.5 flex-wrap pt-1">
                {WEEKDAY_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => toggleWeekday(opt.value)}
                    className={`px-3 py-1 rounded-full text-xs border cursor-pointer transition-colors ${
                      weekdays.includes(opt.value)
                        ? 'bg-primary text-primary-foreground border-primary'
                        : 'bg-background hover:bg-accent'
                    }`}
                  >
                    {t(opt.key)}
                  </button>
                ))}
              </div>
            )}

            {/* Q4 MCP事件订阅: 服务名必填, 方法与关键词为空表示不过滤 */}
            {scheduleType === 'mcp_event' && (
              <div className="pt-1 space-y-2">
                <Input
                  value={mcpServerName}
                  onChange={(e) => setMcpServerName(e.target.value)}
                  placeholder={t('automation.form.mcpServerNamePlaceholder')}
                  maxLength={255}
                  className="text-xs"
                />
                <Input
                  value={mcpEventMethods}
                  onChange={(e) => setMcpEventMethods(e.target.value)}
                  placeholder={t('automation.form.mcpMethodsPlaceholder')}
                  className="text-xs"
                />
                <Input
                  value={mcpEventKeyword}
                  onChange={(e) => setMcpEventKeyword(e.target.value)}
                  placeholder={t('automation.form.mcpKeywordPlaceholder')}
                  maxLength={255}
                  className="text-xs"
                />
              </div>
            )}

            {/* Q4-B3事件直通: 事件类型可选配置直通会话(事件注入既有会话续接) */}
            {isEvent && (
              <div className="pt-1">
                <Input
                  value={webhookDirectSessionId}
                  onChange={(e) => setWebhookDirectSessionId(e.target.value)}
                  placeholder={t('automation.form.directSessionPlaceholder')}
                  maxLength={64}
                  className="text-xs"
                />
                <p className="text-xs text-muted-foreground mt-1">
                  {scheduleType === 'webhook'
                    ? t('automation.form.directSessionWebhookNote')
                    : t('automation.form.directSessionMcpNote')}
                  {t('automation.form.directSessionSuffix')}
                </p>
              </div>
            )}

            {/* Q4事件过滤: 静默时段/来源白名单(只影响事件触发, 不影响手动执行) */}
            {isEvent && (
              <div className="pt-1 space-y-2">
                <Label className="text-xs">{t('automation.form.quietHours')}</Label>
                <div className="flex items-center gap-2 flex-wrap">
                  <Input
                    type="time"
                    value={quietHoursStart}
                    onChange={(e) => setQuietHoursStart(e.target.value)}
                    className="w-[120px]"
                  />
                  <span className="text-xs text-muted-foreground">{t('automation.form.quietHoursTo')}</span>
                  <Input
                    type="time"
                    value={quietHoursEnd}
                    onChange={(e) => setQuietHoursEnd(e.target.value)}
                    className="w-[120px]"
                  />
                  <span className="text-xs text-muted-foreground">
                    {t('automation.form.quietHoursHint')}
                  </span>
                </div>
                {scheduleType === 'webhook' && (
                  <Input
                    value={allowedCidrs}
                    onChange={(e) => setAllowedCidrs(e.target.value)}
                    placeholder={t('automation.form.cidrsPlaceholder')}
                    className="text-xs"
                  />
                )}
              </div>
            )}
          </div>

          {/* 执行环境(S4): local_node=本机任务, 触发时校验桌面端在线 */}
          <div className="space-y-1.5">
            <Label>{t('automation.form.execEnv')}</Label>
            <div className="flex gap-2 flex-wrap items-center">
              <Select
                value={executionEnv}
                onValueChange={(value) => setExecutionEnv(value as TaskExecutionEnv)}
                className="w-auto shrink-0"
              >
                <SelectTrigger className="h-9">
                  <SelectValue
                    placeholder={t(
                      EXECUTION_ENVS.find((env) => env.value === executionEnv)?.key ??
                        'automation.form.execEnv.auto',
                    )}
                  />
                </SelectTrigger>
                <SelectContent>
                  {EXECUTION_ENVS.map((env) => (
                    <SelectItem key={env.value} value={env.value}>
                      {t(env.key)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <span className="text-xs text-muted-foreground">
                {executionEnv === 'local_node'
                  ? t('automation.form.execEnv.localNodeHint')
                  : t('automation.form.execEnv.cloudHint')}
              </span>
            </div>
          </div>

          {/* 任务指令 + 附件(合并为输入框, 参考 chat-input.tsx 布局) */}
          <div className="space-y-1.5">
            <Label>{t('automation.form.message')}</Label>
            <AttachmentUploader
              value={attachments}
              onChange={setAttachments}
            >
              <textarea
                ref={messageRef}
                value={message}
                onChange={(e) => {
                  setMessage(e.target.value)
                  adjustTextareaHeight()
                }}
                placeholder={t('automation.form.messagePlaceholder')}
                rows={1}
                className="scrollbar-hide outline-none w-full text-sm resize-none overflow-y-auto min-h-[40px]"
                style={{maxHeight: '200px'}}
              />
            </AttachmentUploader>
          </div>

          {/* Q5例程绑定: 触发时以例程模板渲染替代静态指令 */}
          <div className="space-y-1.5">
            <Label>{t('automation.form.routine')}</Label>
            <div className="flex gap-2 flex-wrap items-center">
              <Select
                value={routineId}
                onValueChange={setRoutineId}
                className="w-auto shrink-0"
              >
                <SelectTrigger className="h-9">
                  <SelectValue placeholder={selectedRoutineLabel} />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="">{t('automation.form.routineNone')}</SelectItem>
                  {routines.map((r) => (
                    <SelectItem key={r.routine_id} value={r.routine_id}>
                      {r.name}
                      {r.slots.length > 0
                        ? t('automation.form.routineSlots', { count: r.slots.length })
                        : ''}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <span className="text-xs text-muted-foreground">
                {routineId
                  ? t('automation.form.routineBoundHint')
                  : t('automation.form.routineUnboundHint')}
              </span>
            </div>
          </div>

          {/* 启用开关 */}
          <div className="flex items-center gap-2">
            <Switch checked={enabled} onCheckedChange={setEnabled} />
            <Label className="cursor-pointer" onClick={() => setEnabled(!enabled)}>
              {t('automation.form.enabled')}
            </Label>
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting
              ? t('automation.common.submitting')
              : editingTask
                ? t('common.save')
                : t('common.create')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
