'use client'

import { useState, useCallback, useEffect, type CSSProperties } from 'react'
import { deferTask } from '@/lib/defer'
import { Button } from '@/components/ui/button'
import { toast } from 'sonner'
import { MoreVertical, Play, Pencil, Trash2, Plus } from 'lucide-react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { templateTaskApi } from '@/lib/api'
import type { TemplateTask } from '@/lib/api/types'
import { useMotion } from '@/providers/motion-provider'
import { TemplateTaskFormDialog } from './template-task-form-dialog'
import { TemplateTriggerDialog } from './template-trigger-dialog'
import { formatDateTime } from './schedule-desc'

/**
 * 模板任务列表视图
 *
 * 展示模板卡片: 名称/指令摘要/附件数/最近触发时间, 操作: 触发/编辑/删除
 */
export function TemplateTaskList() {
  const { enabled: motionEnabled } = useMotion()
  const [tasks, setTasks] = useState<TemplateTask[]>([])
  const [loading, setLoading] = useState(true)
  const [formOpen, setFormOpen] = useState(false)
  const [triggerOpen, setTriggerOpen] = useState(false)
  const [editingTask, setEditingTask] = useState<TemplateTask | null>(null)
  const [triggerTask, setTriggerTask] = useState<TemplateTask | null>(null)
  /** 删除确认弹窗目标(非null时显示弹窗) */
  const [deleteTarget, setDeleteTarget] = useState<TemplateTask | null>(null)
  const [deleting, setDeleting] = useState(false)

  const fetchTasks = useCallback(async () => {
    try {
      setLoading(true)
      const data = await templateTaskApi.list()
      setTasks(data.tasks || [])
    } catch {
      toast.error('加载模板任务列表失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    deferTask(fetchTasks)
  }, [fetchTasks])

  const handleTrigger = (task: TemplateTask) => {
    setTriggerTask(task)
    setTriggerOpen(true)
  }

  const handleEdit = (task: TemplateTask) => {
    setEditingTask(task)
    setFormOpen(true)
  }

  const handleCreate = () => {
    setEditingTask(null)
    setFormOpen(true)
  }

  /** 点击删除按钮,打开确认弹窗 */
  const handleDeleteClick = (task: TemplateTask) => {
    setDeleteTarget(task)
  }

  /** 确认删除(弹窗确认按钮) */
  const handleDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await templateTaskApi.delete(deleteTarget.task_id)
      toast.success('删除成功')
      fetchTasks()
    } catch {
      toast.error('删除失败')
    } finally {
      setDeleting(false)
      setDeleteTarget(null)
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex justify-between items-center">
        <p className="text-sm text-muted-foreground">
          {loading ? '加载中...' : `共 ${tasks.length} 个模板`}
        </p>
        <Button size="sm" onClick={handleCreate}>
          <Plus className="h-4 w-4" />
          新建模板
        </Button>
      </div>

      {tasks.length === 0 && !loading ? (
        <div className={`text-center py-16 text-muted-foreground${motionEnabled ? ' motion-fade-up' : ''}`}>
          <p>暂无模板任务</p>
          <p className="text-xs mt-1">将常用指令保存为模板, 改改参数就跑一次</p>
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
                  {task.description && (
                    <span className="text-xs text-muted-foreground truncate">{task.description}</span>
                  )}
                </div>
                <div className="text-xs text-muted-foreground mt-0.5 truncate">
                  {task.message}
                </div>
                <div className="text-xs text-muted-foreground mt-0.5">
                  附件: {task.attachments.length} 个
                  {task.last_triggered_at && ` | 最近触发: ${formatDateTime(task.last_triggered_at)}`}
                </div>
              </div>

              <div className="flex items-center gap-1">
                <Button
                  variant="outline"
                  size="sm"
                  className="cursor-pointer"
                  onClick={() => handleTrigger(task)}
                >
                  <Play className="h-3.5 w-3.5" />
                  触发
                </Button>
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button variant="ghost" size="icon" className="h-8 w-8 cursor-pointer focus-visible:ring-0">
                      <MoreVertical className="h-4 w-4" />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem onClick={() => handleEdit(task)} className="cursor-pointer">
                      <Pencil className="h-4 w-4 mr-2" />
                      编辑
                    </DropdownMenuItem>
                    <DropdownMenuItem
                      onClick={() => handleDeleteClick(task)}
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

      <TemplateTaskFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        editingTask={editingTask}
        onSuccess={fetchTasks}
      />
      <TemplateTriggerDialog
        open={triggerOpen}
        onOpenChange={setTriggerOpen}
        task={triggerTask}
        onSuccess={fetchTasks}
      />

      {/* 删除确认弹窗 */}
      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        description={<>确定删除模板「{deleteTarget?.name}」吗? 执行历史将一并删除。</>}
        loading={deleting}
        onConfirm={handleDelete}
      />
    </div>
  )
}
