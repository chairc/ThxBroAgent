'use client'

import {useState, useCallback, useEffect} from 'react'
import { deferTask } from '@/lib/defer'
import {useRouter} from 'next/navigation'
import {toast} from 'sonner'
import {ArrowLeft, CheckCircle2, XCircle, Clock, Trash2} from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {Button} from '@/components/ui/button'
import {taskExecutionApi, ApiError} from '@/lib/api'
import type {TaskExecution, TaskExecutionStatus} from '@/lib/api/types'
import {formatDateTime, durationText, dispatchExecutionChanged, TASK_EXECUTION_CHANGED_EVENT} from './schedule-desc'

/** 执行状态展示配置 */
const STATUS_CONFIG: Record<
  TaskExecutionStatus,
  {icon: typeof CheckCircle2; color: string; label: string}
> = {
  success: {icon: CheckCircle2, color: 'text-green-500 dark:text-green-400', label: '成功'},
  failed: {icon: XCircle, color: 'text-destructive', label: '失败'},
  running: {icon: Clock, color: 'text-blue-500 dark:text-blue-400', label: '执行中'},
}

/** 状态筛选选项 */
const STATUS_FILTERS: {value: string; label: string}[] = [
  {value: '', label: '全部状态'},
  {value: 'success', label: '成功'},
  {value: 'failed', label: '失败'},
  {value: 'running', label: '执行中'},
]

/** 触发方式筛选选项 */
const TRIGGER_FILTERS: {value: string; label: string}[] = [
  {value: '', label: '全部'},
  {value: 'manual', label: '手动'},
  {value: 'schedule', label: '自动'},
]

type TaskSessionHistoryProps = {
  /** 自动化任务id */
  taskId: string
  /** 任务名称(展示用) */
  taskName: string
  /** 返回任务列表回调 */
  onBack: () => void
}

/**
 * 任务会话执行历史(侧边栏内嵌视图)
 *
 * 点击合并的定时任务会话后展示, 列出该任务的所有执行记录,
 * 支持按执行状态/触发方式筛选, 点击记录跳转对应会话详情。
 */
export function TaskSessionHistory({taskId, taskName, onBack}: TaskSessionHistoryProps) {
  const router = useRouter()
  const [executions, setExecutions] = useState<TaskExecution[]>([])
  const [loading, setLoading] = useState(true)
  const [statusFilter, setStatusFilter] = useState('')
  const [triggerFilter, setTriggerFilter] = useState('')
  /** 删除确认弹窗目标(非null时显示弹窗) */
  const [deleteTarget, setDeleteTarget] = useState<TaskExecution | null>(null)
  const [deleting, setDeleting] = useState(false)

  const fetchExecutions = useCallback(async () => {
    try {
      setLoading(true)
      const params: Record<string, string | number> = {
        task_id: taskId,
        limit: 100,
      }
      if (statusFilter) params.status = statusFilter
      if (triggerFilter) params.trigger_type = triggerFilter
      const data = await taskExecutionApi.list(params)
      setExecutions(data.executions || [])
    } catch {
      toast.error('加载执行历史失败')
    } finally {
      setLoading(false)
    }
  }, [taskId, statusFilter, triggerFilter])

  useEffect(() => {
    deferTask(fetchExecutions)
  }, [fetchExecutions])

  // 30s轮询刷新进行中的记录
  useEffect(() => {
    const interval = setInterval(fetchExecutions, 30000)
    return () => clearInterval(interval)
  }, [fetchExecutions])

  // 跨视图同步: 其他视图删除执行记录时刷新本视图
  useEffect(() => {
    const handler = () => fetchExecutions()
    window.addEventListener(TASK_EXECUTION_CHANGED_EVENT, handler)
    return () => window.removeEventListener(TASK_EXECUTION_CHANGED_EVENT, handler)
  }, [fetchExecutions])

  const handleClick = (exec: TaskExecution) => {
    if (exec.session_id) {
      router.push(`/sessions/${exec.session_id}`)
    }
  }

  /** 点击删除按钮,打开确认弹窗 */
  const handleDeleteClick = (exec: TaskExecution, e: React.MouseEvent) => {
    e.stopPropagation()
    setDeleteTarget(exec)
  }

  /** 确认删除(弹窗确认按钮) */
  const confirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await taskExecutionApi.delete(deleteTarget.execution_id)
      toast.success('删除成功')
      fetchExecutions()
      dispatchExecutionChanged()
    } catch (err) {
      if (err instanceof ApiError && err.code === 404) {
        toast.success('记录已删除')
        fetchExecutions()
        dispatchExecutionChanged()
      } else {
        toast.error(err instanceof Error ? err.message : '删除失败')
      }
    } finally {
      setDeleting(false)
      setDeleteTarget(null)
    }
  }

  return (
    <div className="flex flex-col gap-2">
      {/* 顶部: 返回按钮 + 任务信息卡 */}
      <button
        onClick={onBack}
        className="group inline-flex cursor-pointer items-center gap-1 self-start rounded-md px-1.5 py-1 text-xs font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
      >
        <ArrowLeft className="h-3.5 w-3.5 transition-transform group-hover:-translate-x-0.5"/>
        返回任务列表
      </button>
      <div className="rounded-lg border bg-card px-3 py-2">
        <h3 className="truncate text-sm font-semibold">{taskName}</h3>
        <p className="mt-0.5 text-xs text-muted-foreground">
          {loading ? '加载中...' : `共 ${executions.length} 条执行记录`}
        </p>
      </div>

      {/* 筛选区 */}
      <div className="flex flex-col gap-1.5 px-1 pb-2">
        <div className="flex gap-1 flex-wrap">
          {STATUS_FILTERS.map((opt) => (
            <button
              key={opt.value}
              onClick={() => setStatusFilter(opt.value)}
              className={`px-2 py-0.5 text-xs rounded cursor-pointer transition-colors ${
                statusFilter === opt.value
                  ? 'bg-primary text-primary-foreground'
                  : 'bg-muted text-muted-foreground hover:text-foreground'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
        <div className="flex gap-1 flex-wrap">
          {TRIGGER_FILTERS.map((opt) => (
            <button
              key={opt.value}
              onClick={() => setTriggerFilter(opt.value)}
              className={`px-2 py-0.5 text-xs rounded cursor-pointer transition-colors ${
                triggerFilter === opt.value
                  ? 'bg-primary text-primary-foreground'
                  : 'bg-muted text-muted-foreground hover:text-foreground'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {/* 执行记录列表 */}
      <div className="flex-1 overflow-y-auto space-y-1.5">
        {executions.length === 0 && !loading ? (
          <div className="text-center py-8 text-sm text-muted-foreground">
            <p>暂无执行记录</p>
            <p className="text-xs mt-1">触发任务后, 执行记录将在此展示</p>
          </div>
        ) : (
          executions.map((exec) => {
            const config = STATUS_CONFIG[exec.status] || STATUS_CONFIG.running
            const Icon = config.icon
            return (
              <div
                key={exec.execution_id}
                className={`group flex items-center gap-2 p-2 rounded-lg border bg-card transition-shadow ${
                  exec.session_id ? 'hover:shadow-sm cursor-pointer' : ''
                }`}
                onClick={() => handleClick(exec)}
              >
                <Icon className={`h-4 w-4 flex-shrink-0 ${config.color}`}/>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span className={`text-xs px-1 py-0.5 rounded ${config.color} bg-muted`}>
                      {config.label}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {exec.trigger_type === 'manual' ? '手动' : '自动'}
                    </span>
                  </div>
                  <div className="text-xs text-muted-foreground mt-0.5">
                    {formatDateTime(exec.started_at)}
                    {exec.finished_at && ` · ${durationText(exec.started_at, exec.finished_at)}`}
                  </div>
                  {exec.error && (
                    <p className="text-xs text-destructive mt-0.5 truncate">{exec.error}</p>
                  )}
                </div>
                {/* 删除按钮(hover显示) */}
                <button
                  onClick={(e) => handleDeleteClick(exec, e)}
                  className="p-1 rounded cursor-pointer opacity-0 group-hover:opacity-100 hover:bg-destructive/10 hover:text-destructive transition-all"
                  title="删除"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            )
          })
        )}
      </div>

      {/* 删除确认弹窗 */}
      <Dialog open={deleteTarget !== null} onOpenChange={(open) => !open && setDeleteTarget(null)}>
        <DialogContent className="sm:max-w-[440px]">
          <DialogHeader>
            <DialogTitle className="text-lg font-semibold">确认删除</DialogTitle>
            <DialogDescription className="text-sm text-muted-foreground leading-relaxed">
              确定删除此执行记录吗? 此操作不可撤销。
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              variant="outline"
              className="cursor-pointer"
              onClick={() => setDeleteTarget(null)}
              disabled={deleting}
            >
              取消
            </Button>
            <Button
              className="cursor-pointer"
              onClick={confirmDelete}
              disabled={deleting}
            >
              {deleting ? '删除中...' : '确认删除'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
