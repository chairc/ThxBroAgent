'use client'

import { useState, useCallback, useEffect, type CSSProperties } from 'react'
import { deferTask } from '@/lib/defer'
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
import { RoutineCreateDialog } from './routine-create-dialog'
import { formatDateTime } from './schedule-desc'

/**
 * Q5例程列表视图(会话轨迹→例程→触发复用)
 *
 * 卡片: 名称/描述/模板摘要({{槽位}}高亮)/槽位数/绑定任务数/来源会话
 * 操作: 启停(Switch)/删除(有绑定时后端拒绝); 创建=从既有会话蒸馏
 */
export function RoutineList() {
  const { enabled: motionEnabled } = useMotion()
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
      const message = err instanceof Error ? err.message : '加载例程列表失败'
      setError(message)
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    deferTask(fetchRoutines)
  }, [fetchRoutines])

  const handleToggle = async (routine: Routine) => {
    try {
      if (routine.enabled) {
        await routineApi.disable(routine.routine_id)
        toast.success('已停用(绑定任务触发将使用静态指令)')
      } else {
        await routineApi.enable(routine.routine_id)
        toast.success('已启用')
      }
      fetchRoutines()
    } catch {
      toast.error('操作失败')
    }
  }

  const handleDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await routineApi.delete(deleteTarget.routine_id)
      toast.success('删除成功')
      fetchRoutines()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败(例程可能仍被任务绑定)')
    } finally {
      setDeleting(false)
      setDeleteTarget(null)
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex justify-between items-center">
        <p className="text-sm text-muted-foreground">
          {loading ? '加载中...' : `共 ${routines.length} 个例程`}
        </p>
        <Button size="sm" onClick={() => setCreateOpen(true)}>
          <Plus className="h-4 w-4" />
          从会话创建
        </Button>
      </div>

      {routines.length === 0 && !loading ? (
        error ? (
          <div className="text-center py-16 text-destructive">
            <p className="text-sm">{error}</p>
            <Button size="sm" variant="outline" className="mt-3 cursor-pointer" onClick={() => void fetchRoutines()}>
              重试
            </Button>
          </div>
        ) : (
          <div className={`text-center py-16 text-muted-foreground${motionEnabled ? ' motion-fade-up' : ''}`}>
            <p>暂无例程</p>
            <p className="text-xs mt-1">
              把一次成功的会话固化为参数化任务模板, 在定时任务中绑定即可复用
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
                      已停用
                    </span>
                  )}
                  {routine.slots.length > 0 && (
                    <span className="text-xs px-1.5 py-0.5 rounded bg-primary/10 text-primary">
                      {routine.slots.length}个槽位
                    </span>
                  )}
                  {routine.task_binding_count > 0 && (
                    <span className="text-xs px-1.5 py-0.5 rounded bg-muted text-muted-foreground">
                      绑定{routine.task_binding_count}个任务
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
                  {routine.source_session_id && ` | 源会话: ${routine.source_session_id.slice(0, 8)}…`}
                  {routine.created_at && ` | 创建: ${formatDateTime(routine.created_at)}`}
                </div>
              </div>

              <div className="flex items-center gap-2">
                <Switch
                  checked={routine.enabled}
                  onCheckedChange={() => handleToggle(routine)}
                />
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button variant="ghost" size="icon" className="h-8 w-8 cursor-pointer focus-visible:ring-0" aria-label={`例程操作: ${routine.name}`}>
                      <MoreVertical className="h-4 w-4" />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem
                      onClick={() => setDeleteTarget(routine)}
                      className="cursor-pointer text-destructive"
                    >
                      <Trash2 className="h-4 w-4 mr-2" />
                      删除
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            </div>
          ))}
        </div>
      )}

      <RoutineCreateDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        onSuccess={fetchRoutines}
      />

      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title="删除例程"
        description={
          deleteTarget
            ? `确定删除例程「${deleteTarget.name}」?${deleteTarget.task_binding_count > 0 ? ` 该例程仍被${deleteTarget.task_binding_count}个定时任务绑定,需先在任务中解除绑定。` : ''}`
            : ''
        }
        confirmText="删除"
        destructive
        loading={deleting}
        onConfirm={handleDelete}
      />
    </div>
  )
}
