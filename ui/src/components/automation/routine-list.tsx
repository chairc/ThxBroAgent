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
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import { toast } from 'sonner'
import { MoreVertical, Trash2, Plus } from 'lucide-react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { routineApi } from '@/lib/api'
import type { Routine } from '@/lib/api/types'
import { useMotion } from '@/providers/motion-provider'
import { useI18n } from '@/i18n/provider'
import { RoutineCreateDialog } from './routine-create-dialog'
import { formatDateTime } from './schedule-desc'

/**
 * Q5例程列表视图(会话轨迹→例程→触发复用)
 *
 * 卡片: 名称/描述/模板摘要({{槽位}}高亮)/槽位数/绑定任务数/来源会话
 * 操作: 启停(Switch)/删除(有绑定时后端拒绝); 创建=从既有会话蒸馏
 */
export function RoutineList({ canWrite }: Readonly<{ canWrite: boolean }>) {
  const { enabled: motionEnabled } = useMotion()
  const { t } = useI18n()
  const [routines, setRoutines] = useState<Routine[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [createOpen, setCreateOpen] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<Routine | null>(null)
  const [deleting, setDeleting] = useState(false)

  const fetchRoutines = useCallback(async () => {
    try {
      setLoading(true)
      setError(null)
      const data = await routineApi.list()
      setRoutines(data.routines || [])
    } catch (err) {
      const message = err instanceof Error ? err.message : t('automation.routine.loadFailed')
      setError(message)
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }, [t])

  useEffect(() => {
    deferTask(fetchRoutines)
  }, [fetchRoutines])

  const handleToggle = async (routine: Routine) => {
    if (!canWrite) return
    try {
      if (routine.enabled) {
        await routineApi.disable(routine.routine_id)
        toast.success(t('automation.routine.disabled'))
      } else {
        await routineApi.enable(routine.routine_id)
        toast.success(t('automation.routine.enabled'))
      }
      fetchRoutines()
    } catch {
      toast.error(t('automation.common.operationFailed'))
    }
  }

  const handleDelete = async () => {
    if (!canWrite || !deleteTarget) return
    setDeleting(true)
    try {
      await routineApi.delete(deleteTarget.routine_id)
      toast.success(t('automation.common.deleteSuccess'))
      fetchRoutines()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('automation.routine.deleteFailed'))
    } finally {
      setDeleting(false)
      setDeleteTarget(null)
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex justify-between items-center">
        <p className="text-sm text-muted-foreground">
          {loading ? t('common.loading') : t('automation.routine.total', { count: routines.length })}
        </p>
        {canWrite && (
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" />
            {t('automation.routine.create')}
          </Button>
        )}
      </div>

      {routines.length === 0 && !loading ? (
        error ? (
          <div className="text-center py-16 text-destructive">
            <p className="text-sm">{error}</p>
            <Button size="sm" variant="outline" className="mt-3 cursor-pointer" onClick={() => void fetchRoutines()}>
              {t('common.retry')}
            </Button>
          </div>
        ) : (
          <div className={`text-center py-16 text-muted-foreground${motionEnabled ? ' motion-fade-up' : ''}`}>
            <p>{t('automation.routine.empty')}</p>
            <p className="text-xs mt-1">
              {t('automation.routine.emptyHint')}
            </p>
          </div>
        )
      ) : (
        <div className="space-y-2">
          {routines.map((routine, index) => (
            <div
              key={routine.routine_id}
              className={`flex items-center justify-between gap-3 p-3 rounded-lg border bg-card hover:shadow-sm transition-shadow${motionEnabled ? ' motion-list-item' : ''}`}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                  : undefined
              }
            >
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-medium text-sm truncate">{routine.name}</span>
                  {!routine.enabled && (
                    <span className="text-xs px-1.5 py-0.5 rounded bg-muted text-muted-foreground">
                      {t('automation.taskList.disabledBadge')}
                    </span>
                  )}
                  {routine.slots.length > 0 && (
                    <span className="text-xs px-1.5 py-0.5 rounded bg-primary/10 text-primary">
                      {t('automation.routine.slots', { count: routine.slots.length })}
                    </span>
                  )}
                  {routine.task_binding_count > 0 && (
                    <span className="text-xs px-1.5 py-0.5 rounded bg-muted text-muted-foreground">
                      {t('automation.routine.bindings', { count: routine.task_binding_count })}
                    </span>
                  )}
                </div>
                {routine.description && (
                  <div className="text-xs text-muted-foreground mt-0.5 truncate">
                    {routine.description}
                  </div>
                )}
                <div className="text-xs text-muted-foreground mt-0.5 break-all line-clamp-2">
                  {routine.template}
                </div>
                <div className="text-xs text-muted-foreground mt-0.5">
                  v{routine.version}
                  {routine.source_session_id && ` | ${t('automation.routine.sourceSession', { id: routine.source_session_id.slice(0, 8) })}`}
                  {routine.created_at && ` | ${t('automation.routine.createdAt', { time: formatDateTime(routine.created_at) })}`}
                </div>
              </div>

              {canWrite && (
              <div className="flex items-center gap-2">
                <Switch
                  checked={routine.enabled}
                  onCheckedChange={() => handleToggle(routine)}
                />
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button variant="ghost" size="icon" className="h-8 w-8 cursor-pointer focus-visible:ring-0" aria-label={t('automation.routine.actionsAria', { name: routine.name })}>
                      <MoreVertical className="h-4 w-4" />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem
                      onClick={() => setDeleteTarget(routine)}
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
          <RoutineCreateDialog
            open={createOpen}
            onOpenChange={setCreateOpen}
            onSuccess={fetchRoutines}
          />

          <ConfirmDialog
            open={deleteTarget !== null}
            onOpenChange={(open) => !open && setDeleteTarget(null)}
            title={t('automation.routine.deleteTitle')}
            description={
              deleteTarget
                ? `${t('automation.routine.deleteConfirm', { name: deleteTarget.name })}${
                    deleteTarget.task_binding_count > 0
                      ? t('automation.routine.deleteBoundNote', { count: deleteTarget.task_binding_count })
                      : ''
                  }`
                : ''
            }
            confirmText={t('common.delete')}
            destructive
            loading={deleting}
            onConfirm={handleDelete}
          />
        </>
      )}
    </div>
  )
}
