'use client'

import {useState, useCallback, useEffect, useRef} from 'react'
import {useRouter} from 'next/navigation'
import {toast} from 'sonner'
import {CheckCircle2, XCircle, Clock, Search, Trash2, ChevronLeft, ChevronRight} from 'lucide-react'
import {ConfirmDialog} from '@/components/ui/confirm-dialog'
import {taskExecutionApi, ApiError} from '@/lib/api'
import type {TaskExecution, TaskExecutionStatus, ExecutionPaginationMeta} from '@/lib/api/types'
import { deferTask } from '@/lib/defer'
import {formatDateTime, durationText, groupByDate, dispatchExecutionChanged, TASK_EXECUTION_CHANGED_EVENT} from './schedule-desc'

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

const PAGE_SIZE = 20

/**
 * 执行历史视图(全局)
 *
 * 服务端分页 + 任务名搜索(防抖) + 状态/触发方式筛选。
 * 按日期分组(今天/昨天/更早), 每条: 状态图标/任务名/触发方式/开始时间/耗时。
 * 支持单条删除, 点击记录跳转对应会话。
 */
export function ExecutionHistoryList() {
  const router = useRouter()
  const [executions, setExecutions] = useState<TaskExecution[]>([])
  const [loading, setLoading] = useState(true)
  const [statusFilter, setStatusFilter] = useState('')
  const [triggerFilter, setTriggerFilter] = useState('')
  /** 搜索输入(即时, 用于受控输入框) */
  const [searchInput, setSearchInput] = useState('')
  /** 搜索查询(防抖后的值, 用于API请求) */
  const [searchQuery, setSearchQuery] = useState('')
  const [page, setPage] = useState(1)
  const [pagination, setPagination] = useState<ExecutionPaginationMeta | null>(null)
  /** 删除确认弹窗目标(非null时显示弹窗) */
  const [deleteTarget, setDeleteTarget] = useState<TaskExecution | null>(null)
  const [deleting, setDeleting] = useState(false)

  /** 当前筛选条件引用(供删除后刷新使用) */
  const filtersRef = useRef({statusFilter, triggerFilter, searchQuery, page})
  useEffect(() => {
    filtersRef.current = {statusFilter, triggerFilter, searchQuery, page}
  })

  const fetchExecutions = useCallback(async (
    targetPage: number,
    status?: string,
    triggerType?: string,
    taskName?: string,
  ) => {
    try {
      setLoading(true)
      const data = await taskExecutionApi.list({
        page: targetPage,
        page_size: PAGE_SIZE,
        status: status || undefined,
        trigger_type: triggerType || undefined,
        task_name: taskName || undefined,
      })
      setExecutions(data.executions || [])
      setPagination(data.pagination || null)
    } catch {
      toast.error('加载执行历史失败')
    } finally {
      setLoading(false)
    }
  }, [])

  // 搜索输入防抖(300ms)
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearchQuery(searchInput.trim())
    }, 300)
    return () => clearTimeout(timer)
  }, [searchInput])

  // 筛选条件变化时重置到第1页并重新加载
  useEffect(() => {
    deferTask(() => {
      fetchExecutions(1, statusFilter, triggerFilter, searchQuery)
      setPage(1)
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter, triggerFilter, searchQuery])

  // 30s轮询刷新进行中的记录(仅当前页)
  useEffect(() => {
    const interval = setInterval(() => {
      const f = filtersRef.current
      fetchExecutions(f.page, f.statusFilter, f.triggerFilter, f.searchQuery)
    }, 30000)
    return () => clearInterval(interval)
  }, [fetchExecutions])

  // 跨视图同步: 其他视图删除执行记录时刷新本视图
  useEffect(() => {
    const handler = () => {
      const f = filtersRef.current
      fetchExecutions(f.page, f.statusFilter, f.triggerFilter, f.searchQuery)
    }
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
      const f = filtersRef.current
      if (executions.length === 1 && f.page > 1) {
        const newPage = f.page - 1
        setPage(newPage)
        fetchExecutions(newPage, f.statusFilter, f.triggerFilter, f.searchQuery)
      } else {
        fetchExecutions(f.page, f.statusFilter, f.triggerFilter, f.searchQuery)
      }
      dispatchExecutionChanged()
    } catch (err) {
      if (err instanceof ApiError && err.code === 404) {
        toast.success('记录已删除')
        const f = filtersRef.current
        if (executions.length === 1 && f.page > 1) {
          const newPage = f.page - 1
          setPage(newPage)
          fetchExecutions(newPage, f.statusFilter, f.triggerFilter, f.searchQuery)
        } else {
          fetchExecutions(f.page, f.statusFilter, f.triggerFilter, f.searchQuery)
        }
        dispatchExecutionChanged()
      } else {
        toast.error(err instanceof Error ? err.message : '删除失败')
      }
    } finally {
      setDeleting(false)
      setDeleteTarget(null)
    }
  }

  const handlePageChange = (newPage: number) => {
    if (loading) return
    const totalPages = pagination?.total_pages ?? 1
    if (newPage < 1 || newPage > totalPages) return
    setPage(newPage)
    const f = filtersRef.current
    fetchExecutions(newPage, f.statusFilter, f.triggerFilter, f.searchQuery)
  }

  const total = pagination?.total ?? executions.length
  const totalPages = pagination?.total_pages ?? 1

  /** 渲染筛选区 */
  const renderFilters = () => (
    <div className="flex items-center gap-3 flex-wrap">
      {/* 任务名搜索 */}
      <div className="relative flex-1 min-w-[200px] max-w-xs">
        <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
        <input
          type="text"
          placeholder="搜索任务名称..."
          value={searchInput}
          onChange={(e) => setSearchInput(e.target.value)}
          className="w-full pl-8 pr-3 py-1.5 text-sm rounded-md border bg-background outline-none focus:ring-1 focus:ring-ring"
        />
      </div>
      {/* 状态筛选 */}
      <div className="inline-flex rounded-lg border bg-muted p-0.5">
        {STATUS_FILTERS.map((opt) => (
          <button
            key={opt.value}
            onClick={() => setStatusFilter(opt.value)}
            className={`px-3 py-1 text-xs rounded-md cursor-pointer transition-colors ${
              statusFilter === opt.value
                ? 'bg-background text-foreground shadow-sm font-medium'
                : 'text-muted-foreground hover:text-foreground'
            }`}
          >
            {opt.label}
          </button>
        ))}
      </div>
      {/* 触发方式筛选 */}
      <div className="inline-flex rounded-lg border bg-muted p-0.5">
        {TRIGGER_FILTERS.map((opt) => (
          <button
            key={opt.value}
            onClick={() => setTriggerFilter(opt.value)}
            className={`px-3 py-1 text-xs rounded-md cursor-pointer transition-colors ${
              triggerFilter === opt.value
                ? 'bg-background text-foreground shadow-sm font-medium'
                : 'text-muted-foreground hover:text-foreground'
            }`}
          >
            {opt.label}
          </button>
        ))}
      </div>
      <span className="text-xs text-muted-foreground ml-auto">
        {loading ? '加载中...' : `共 ${total} 条`}
      </span>
    </div>
  )

  /** 渲染分页控件 */
  const renderPagination = () => {
    if (total === 0) return null
    return (
      <div className="flex items-center justify-center gap-4 pt-2">
        <button
          onClick={() => handlePageChange(page - 1)}
          disabled={page <= 1 || loading}
          className="p-1 rounded cursor-pointer disabled:opacity-30 disabled:cursor-not-allowed hover:bg-muted transition-colors"
        >
          <ChevronLeft className="h-4 w-4" />
        </button>
        <span className="text-xs text-muted-foreground">
          第 {page} / {totalPages} 页 (共 {total} 条)
        </span>
        <button
          onClick={() => handlePageChange(page + 1)}
          disabled={page >= totalPages || loading}
          className="p-1 rounded cursor-pointer disabled:opacity-30 disabled:cursor-not-allowed hover:bg-muted transition-colors"
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    )
  }

  if (loading && executions.length === 0) {
    return (
      <div className="space-y-4">
        {renderFilters()}
        <div className="text-center py-16 text-muted-foreground">加载中...</div>
      </div>
    )
  }

  if (executions.length === 0) {
    return (
      <div className="space-y-4">
        {renderFilters()}
        <div className="text-center py-16 text-muted-foreground">
          <p>暂无执行历史</p>
          <p className="text-xs mt-1">触发定时任务或模板任务后, 执行记录将在此展示</p>
        </div>
      </div>
    )
  }

  const groups = groupByDate(executions)

  return (
    <div className="space-y-4">
      {renderFilters()}

      {groups.map((group) => (
        <div key={group.label}>
          <h3 className="text-xs font-medium text-muted-foreground mb-2 sticky top-0 bg-background py-1">
            {group.label}
          </h3>
          <div className="space-y-1.5">
            {group.items.map((exec) => {
              const config = STATUS_CONFIG[exec.status] || STATUS_CONFIG.running
              const Icon = config.icon
              return (
                <div
                  key={exec.execution_id}
                  className={`group flex items-center gap-3 p-2.5 rounded-lg border bg-card transition-shadow ${
                    exec.session_id ? 'hover:shadow-sm cursor-pointer' : ''
                  }`}
                  onClick={() => handleClick(exec)}
                >
                  <Icon className={`h-4 w-4 flex-shrink-0 ${config.color}`}/>

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium truncate">{exec.task_name || '未知任务'}</span>
                      <span
                        className={`text-xs px-1.5 py-0.5 rounded ${config.color} bg-muted`}
                      >
                        {config.label}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {exec.trigger_type === 'manual' ? '手动' : '自动'}
                      </span>
                    </div>
                    <div className="text-xs text-muted-foreground mt-0.5">
                      {formatDateTime(exec.started_at)}
                      {exec.finished_at && ` · 耗时 ${durationText(exec.started_at, exec.finished_at)}`}
                      {exec.error && (
                        <span className="text-destructive ml-1">· {exec.error.slice(0, 50)}</span>
                      )}
                    </div>
                  </div>

                  {/* 删除按钮(hover显示) */}
                  <button
                    onClick={(e) => handleDeleteClick(exec, e)}
                    className="p-1.5 rounded cursor-pointer opacity-0 group-hover:opacity-100 hover:bg-destructive/10 hover:text-destructive transition-all"
                    title="删除"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              )
            })}
          </div>
        </div>
      ))}

      {renderPagination()}

      {/* 删除确认弹窗 */}
      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        description={<>确定删除执行记录「{deleteTarget?.task_name || '未知任务'}」吗? 此操作不可撤销。</>}
        loading={deleting}
        onConfirm={confirmDelete}
      />
    </div>
  )
}
