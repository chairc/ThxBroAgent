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

import { useState, useCallback, useEffect, type CSSProperties } from 'react'
import { deferTask } from '@/lib/ui/defer'
import { useRouter } from 'next/navigation'
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import { toast } from 'sonner'
import { MoreVertical, Play, Pencil, Trash2, Plus } from 'lucide-react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { scheduledTaskApi } from '@/lib/api'
import type { ScheduledTask } from '@/lib/api/types'
import { useMotion } from '@/providers/motion-provider'
import { useI18n } from '@/i18n/provider'
import { ScheduledTaskFormDialog } from './scheduled-task-form-dialog'
import { scheduleDesc, formatDateTime } from './schedule-desc'

/**
 * 定时任务列表视图
 *
 * 展示任务卡片: 名称/调度描述/下次执行/启用开关/下拉操作(编辑/立即执行/删除)
 */
export function ScheduledTaskList({ canWrite }: Readonly<{ canWrite: boolean }>) {
  const router = useRouter()
  const { enabled: motionEnabled } = useMotion()
  const { t } = useI18n()
  const [tasks, setTasks] = useState<ScheduledTask[]>([])
  const [loading, setLoading] = useState(true)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [editingTask, setEditingTask] = useState<ScheduledTask | null>(null)
  /** 删除确认弹窗目标(非null时显示弹窗) */
  const [deleteTarget, setDeleteTarget] = useState<ScheduledTask | null>(null)
  const [deleting, setDeleting] = useState(false)

  const fetchTasks = useCallback(async () => {
    try {
      setLoading(true)
      const data = await scheduledTaskApi.list()
      setTasks(data.tasks || [])
    } catch {
      toast.error(t('automation.taskList.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [t])

  useEffect(() => {
    deferTask(fetchTasks)
  }, [fetchTasks])

  const handleToggleEnabled = async (task: ScheduledTask) => {
    if (!canWrite) return
    try {
      if (task.enabled) {
        await scheduledTaskApi.disable(task.task_id)
        toast.success(t('automation.taskList.disabled', { name: task.name }))
      } else {
        await scheduledTaskApi.enable(task.task_id)
        toast.success(t('automation.taskList.enabled', { name: task.name }))
      }
      fetchTasks()
    } catch {
      toast.error(t('automation.common.operationFailed'))
    }
  }

  const handleTrigger = async (task: ScheduledTask) => {
    if (!canWrite) return
    try {
      toast.info(t('automation.taskList.triggering', { name: task.name }))
      const result = await scheduledTaskApi.trigger(task.task_id)
      if (result.session_id) {
        toast.success(t('automation.taskList.triggered'))
        router.push(`/sessions/${result.session_id}`)
      } else {
        toast.warning(t('automation.taskList.noSession'))
        fetchTasks()
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('automation.common.triggerFailed'))
    }
  }

  /** 点击删除按钮,打开确认弹窗 */
  const handleDeleteClick = (task: ScheduledTask) => {
    setDeleteTarget(task)
  }

  /** 确认删除(弹窗确认按钮) */
  const handleDelete = async () => {
    if (!canWrite || !deleteTarget) return
    setDeleting(true)
    try {
      await scheduledTaskApi.delete(deleteTarget.task_id)
      toast.success(t('automation.common.deleteSuccess'))
      fetchTasks()
    } catch {
      toast.error(t('automation.common.deleteFailed'))
    } finally {
      setDeleting(false)
      setDeleteTarget(null)
    }
  }

  const handleEdit = (task: ScheduledTask) => {
    setEditingTask(task)
    setDialogOpen(true)
  }

  const handleCreate = () => {
    setEditingTask(null)
    setDialogOpen(true)
  }

  return (
    <div className="space-y-3">
      <div className="flex justify-between items-center">
        <p className="text-sm text-muted-foreground">
          {loading ? t('common.loading') : t('automation.taskList.total', { count: tasks.length })}
        </p>
        {canWrite && (
          <Button size="sm" onClick={handleCreate}>
            <Plus className="h-4 w-4" />
            {t('automation.taskList.create')}
          </Button>
        )}
      </div>

      {tasks.length === 0 && !loading ? (
        <div className={`text-center py-16 text-muted-foreground${motionEnabled ? ' motion-fade-up' : ''}`}>
          <p>{t('automation.taskList.empty')}</p>
          <p className="text-xs mt-1">{t('automation.taskList.emptyHint')}</p>
        </div>
      ) : (
        <div className="space-y-2">
          {tasks.map((task, index) => (
            <div
              key={task.task_id}
              className={`flex items-center justify-between gap-3 p-3 rounded-lg border bg-card hover:shadow-sm transition-shadow${motionEnabled ? ' motion-list-item' : ''}`}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                  : undefined
              }
            >
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-sm truncate">{task.name}</span>
                  {task.execution_env === 'local_node' && (
                    <span className="shrink-0 text-xs px-1.5 py-0.5 rounded bg-primary/10 text-primary">
                      {t('automation.taskList.localBadge')}
                    </span>
                  )}
                  {!task.enabled && (
                    <span className="text-xs px-1.5 py-0.5 rounded bg-muted text-muted-foreground">
                      {t('automation.taskList.disabledBadge')}
                    </span>
                  )}
                  {task.routine_id && (
                    <span className="shrink-0 text-xs px-1.5 py-0.5 rounded bg-primary/10 text-primary">
                      {t('automation.taskList.routineBadge')}
                    </span>
                  )}
                </div>
                <div className="text-xs text-muted-foreground mt-0.5">
                  {scheduleDesc(task)}
                </div>
                {task.schedule_type === 'webhook' && task.webhook_secret && (
                  <div className="mt-1.5 rounded border bg-muted/40 p-2 text-xs leading-relaxed">
                    <div className="break-all">
                      <span className="text-muted-foreground">{t('automation.taskList.webhookUrl')}</span>{' '}
                      <code className="text-[11px]">{task.webhook_url}</code>
                    </div>
                    <div className="break-all mt-0.5">
                      <span className="text-muted-foreground">{t('automation.taskList.webhookSecret')}</span>{' '}
                      <code className="text-[11px]">{task.webhook_secret}</code>
                    </div>
                    <div className="text-muted-foreground mt-0.5">
                      {t('automation.taskList.webhookUsage')}
                    </div>
                    {task.webhook_direct_session_id && (
                      <div className="break-all mt-0.5">
                        <span className="text-muted-foreground">{t('automation.taskList.directSession')}</span>{' '}
                        <code className="text-[11px]">{task.webhook_direct_session_id}</code>
                        <span className="text-muted-foreground">
                          {' '}{t('automation.taskList.directSessionNote')}
                        </span>
                      </div>
                    )}
                  </div>
                )}
                <div className="text-xs text-muted-foreground mt-0.5">
                  {t('automation.taskList.nextRun', { time: formatDateTime(task.next_run_at) })}
                  {task.last_run_at && ` | ${t('automation.taskList.lastRun', { time: formatDateTime(task.last_run_at) })}`}
                </div>
              </div>

              {canWrite && (
              <div className="flex items-center gap-2">
                <Switch
                  checked={task.enabled}
                  onCheckedChange={() => handleToggleEnabled(task)}
                />
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button variant="ghost" size="icon" className="h-8 w-8 cursor-pointer focus-visible:ring-0">
                      <MoreVertical className="h-4 w-4" />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem onClick={() => handleTrigger(task)} className="cursor-pointer">
                      <Play className="h-4 w-4 mr-2" />
                      {t('automation.taskList.runNow')}
                    </DropdownMenuItem>
                    <DropdownMenuItem onClick={() => handleEdit(task)} className="cursor-pointer">
                      <Pencil className="h-4 w-4 mr-2" />
                      {t('automation.common.edit')}
                    </DropdownMenuItem>
                    <DropdownMenuItem
                      onClick={() => handleDeleteClick(task)}
                      className="cursor-pointer text-destructive"
                    >
                      <Trash2 className="h-4 w-4 mr-2" />
                      {t('common.delete')}
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
              )}
            </div>
          ))}
        </div>
      )}

      {canWrite && (
        <>
          <ScheduledTaskFormDialog
            open={dialogOpen}
            onOpenChange={setDialogOpen}
            editingTask={editingTask}
            onSuccess={fetchTasks}
          />

          {/* 删除确认弹窗 */}
          <ConfirmDialog
            open={deleteTarget !== null}
            onOpenChange={(open) => !open && setDeleteTarget(null)}
            description={t('automation.taskList.deleteConfirm', { name: deleteTarget?.name ?? '' })}
            loading={deleting}
            onConfirm={handleDelete}
          />
        </>
      )}
    </div>
  )
}
