'use client'

import { useState, useEffect, useRef } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { toast } from 'sonner'
import { scheduledTaskApi, routineApi } from '@/lib/api'
import type { ScheduledTask, ScheduleType, TaskExecutionEnv, CreateScheduledTaskParams, Routine } from '@/lib/api/types'
import { AttachmentUploader } from './attachment-uploader'

const WEEKDAY_OPTIONS = [
  { value: 0, label: '周一' },
  { value: 1, label: '周二' },
  { value: 2, label: '周三' },
  { value: 3, label: '周四' },
  { value: 4, label: '周五' },
  { value: 5, label: '周六' },
  { value: 6, label: '周日' },
]

const SCHEDULE_TYPES: { value: ScheduleType; label: string }[] = [
  { value: 'once', label: '仅一次' },
  { value: 'daily', label: '每天' },
  { value: 'weekly', label: '每周' },
  { value: 'monthly', label: '每月' },
  { value: 'cron', label: '自定义cron' },
  { value: 'webhook', label: '外部事件(Webhook)' },
  { value: 'mcp_event', label: 'MCP服务事件' },
]

const EXECUTION_ENVS: { value: TaskExecutionEnv; label: string }[] = [
  { value: 'auto', label: '云端执行' },
  { value: 'local_node', label: '我的电脑' },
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
      toast.error('请填写任务名称')
      return
    }
    if (!message.trim()) {
      toast.error('请填写任务指令')
      return
    }
    // 调度策略必填字段前端校验(与后端_validate_schedule_fields对齐, 提前拦截减少无效请求)
    if (scheduleType === 'once' && !runAt) {
      toast.error('一次性任务必须设置执行时间')
      return
    }
    if (scheduleType === 'weekly' && weekdays.length === 0) {
      toast.error('每周任务必须选择星期')
      return
    }
    if (scheduleType === 'cron' && !cronExpression.trim()) {
      toast.error('cron任务必须填写cron表达式')
      return
    }
    if (scheduleType === 'mcp_event' && !mcpServerName.trim()) {
      toast.error('MCP事件任务必须填写订阅的MCP服务名')
      return
    }
    if (!!quietHoursStart.trim() !== !!quietHoursEnd.trim()) {
      toast.error('静默时段需同时设置开始与结束时间')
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
        toast.success('更新定时任务成功')
      } else {
        await scheduledTaskApi.create(params)
        toast.success('创建定时任务成功')
      }
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '操作失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-[560px] max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{editingTask ? '编辑定时任务' : '新建定时任务'}</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-2">
          {/* 任务名称 */}
          <div className="space-y-1.5">
            <Label>任务名称</Label>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="如: 每日AI新闻简报"
              maxLength={50}
            />
          </div>

          {/* 触发时间 */}
          <div className="space-y-1.5">
            <Label>触发频率</Label>
            <div className="flex gap-2 flex-wrap items-center">
              <select
                className="border rounded px-2 py-1.5 text-sm bg-background"
                value={scheduleType}
                onChange={(e) => setScheduleType(e.target.value as ScheduleType)}
              >
                {SCHEDULE_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </select>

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
                <select
                  className="border rounded px-2 py-1.5 text-sm bg-background"
                  value={dayOfMonth}
                  onChange={(e) => setDayOfMonth(Number(e.target.value))}
                >
                  {Array.from({ length: 31 }, (_, i) => i + 1).map((d) => (
                    <option key={d} value={d}>
                      {d}日
                    </option>
                  ))}
                </select>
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
                    {opt.label}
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
                  placeholder="订阅的MCP服务名(必填, 需与MCP配置中的服务名一致)"
                  maxLength={255}
                  className="text-xs"
                />
                <Input
                  value={mcpEventMethods}
                  onChange={(e) => setMcpEventMethods(e.target.value)}
                  placeholder="通知方法白名单(逗号分隔, 留空=该服务全部通知)"
                  className="text-xs"
                />
                <Input
                  value={mcpEventKeyword}
                  onChange={(e) => setMcpEventKeyword(e.target.value)}
                  placeholder="载荷关键词过滤(留空=不限制, 不区分大小写)"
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
                  placeholder="直通会话ID(可选): 触发事件注入该既有会话续接, 留空每次新建会话"
                  maxLength={64}
                  className="text-xs"
                />
                <p className="text-xs text-muted-foreground mt-1">
                  {scheduleType === 'webhook'
                    ? '保存后任务卡片将展示Webhook入口URL与签名密钥'
                    : 'MCP服务推送的通知命中过滤条件后注入该会话续接'}
                  ;会话ID从会话详情页地址栏获取(sessions/后的一串字符),须为本账号自己的会话
                </p>
              </div>
            )}

            {/* Q4事件过滤: 静默时段/来源白名单(只影响事件触发, 不影响手动执行) */}
            {isEvent && (
              <div className="pt-1 space-y-2">
                <Label className="text-xs">静默时段(可选)</Label>
                <div className="flex items-center gap-2 flex-wrap">
                  <Input
                    type="time"
                    value={quietHoursStart}
                    onChange={(e) => setQuietHoursStart(e.target.value)}
                    className="w-[120px]"
                  />
                  <span className="text-xs text-muted-foreground">至</span>
                  <Input
                    type="time"
                    value={quietHoursEnd}
                    onChange={(e) => setQuietHoursEnd(e.target.value)}
                    className="w-[120px]"
                  />
                  <span className="text-xs text-muted-foreground">
                    支持跨零点;该时段内触发的事件跳过并记录为SKIPPED
                  </span>
                </div>
                {scheduleType === 'webhook' && (
                  <Input
                    value={allowedCidrs}
                    onChange={(e) => setAllowedCidrs(e.target.value)}
                    placeholder="来源IP白名单(CIDR, 逗号分隔, 留空=不限制)"
                    className="text-xs"
                  />
                )}
              </div>
            )}
          </div>

          {/* 执行环境(S4): local_node=本机任务, 触发时校验桌面端在线 */}
          <div className="space-y-1.5">
            <Label>执行环境</Label>
            <div className="flex gap-2 flex-wrap items-center">
              <select
                className="border rounded px-2 py-1.5 text-sm bg-background"
                value={executionEnv}
                onChange={(e) => setExecutionEnv(e.target.value as TaskExecutionEnv)}
              >
                {EXECUTION_ENVS.map((env) => (
                  <option key={env.value} value={env.value}>
                    {env.label}
                  </option>
                ))}
              </select>
              <span className="text-xs text-muted-foreground">
                {executionEnv === 'local_node'
                  ? '在您的电脑上执行, 需桌面连接器在线(离线时该次执行标记失败)'
                  : '云端沙箱执行, 桌面连接器在线时自动附加本机文件能力'}
              </span>
            </div>
          </div>

          {/* 任务指令 + 附件(合并为输入框, 参考 chat-input.tsx 布局) */}
          <div className="space-y-1.5">
            <Label>任务指令</Label>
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
                placeholder="如: 请搜索今天的AI领域新闻并生成一份简报"
                rows={1}
                className="scrollbar-hide outline-none w-full text-sm resize-none overflow-y-auto min-h-[40px]"
                style={{maxHeight: '200px'}}
              />
            </AttachmentUploader>
          </div>

          {/* Q5例程绑定: 触发时以例程模板渲染替代静态指令 */}
          <div className="space-y-1.5">
            <Label>绑定例程(可选)</Label>
            <div className="flex gap-2 flex-wrap items-center">
              <select
                className="border rounded px-2 py-1.5 text-sm bg-background"
                value={routineId}
                onChange={(e) => setRoutineId(e.target.value)}
              >
                <option value="">不绑定(使用下方静态指令)</option>
                {routines.map((r) => (
                  <option key={r.routine_id} value={r.routine_id}>
                    {r.name}{r.slots.length > 0 ? `(${r.slots.length}槽位)` : ''}
                  </option>
                ))}
              </select>
              <span className="text-xs text-muted-foreground">
                {routineId
                  ? '触发时以例程模板渲染(事件数据/日期填槽), 下方指令作为降级兜底'
                  : '在「例程」页从成功会话创建可复用模板'}
              </span>
            </div>
          </div>

          {/* 启用开关 */}
          <div className="flex items-center gap-2">
            <Switch checked={enabled} onCheckedChange={setEnabled} />
            <Label className="cursor-pointer" onClick={() => setEnabled(!enabled)}>
              启用此任务
            </Label>
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting ? '提交中...' : editingTask ? '保存' : '创建'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
