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

import {useState, useEffect} from 'react'
import {useRouter} from 'next/navigation'
import {toast} from 'sonner'
import {Search, Trash2, ChevronLeft, ChevronRight} from 'lucide-react'
import {ConfirmDialog} from '@/components/ui/confirm-dialog'
import {taskExecutionApi, ApiError} from '@/lib/api'
import type {TaskExecution} from '@/lib/api/types'
import {useExecutionHistory} from '@/hooks/use-execution-history'
import {STATUS_CONFIG, STATUS_FILTERS, TRIGGER_FILTERS} from './history-options'
import { useI18n } from '@/i18n/provider'
import {formatDateTime, durationText, groupByDate, dispatchExecutionChanged} from './schedule-desc'

const PAGE_SIZE = 20

/**
 * 执行历史视图(全局)
 *
 * 服务端分页 + 任务名搜索(防抖) + 状态/触发方式筛选。
 * 按日期分组(今天/昨天/更早), 每条: 状态图标/任务名/触发方式/开始时间/耗时。
 * 支持单条删除, 点击记录跳转对应会话。
 */
export function ExecutionHistoryList({ canWrite }: Readonly<{ canWrite: boolean }>) {
  const router = useRouter()
  const { t } = useI18n()
  const [statusFilter, setStatusFilter] = useState('')
  const [triggerFilter, setTriggerFilter] = useState('')
  /** 搜索输入(即时, 用于受控输入框) */
  const [searchInput, setSearchInput] = useState('')
  /** 搜索查询(防抖后的值, 用于API请求) */
  const [searchQuery, setSearchQuery] = useState('')
  const [page, setPage] = useState(1)
  const {executions, pagination, loading} = useExecutionHistory({
    status: statusFilter, trigger_type: triggerFilter, task_name: searchQuery,
    page, page_size: PAGE_SIZE,
  }, setPage)
  /** 删除确认弹窗目标(非null时显示弹窗) */
  const [deleteTarget, setDeleteTarget] = useState<TaskExecution | null>(null)
  const [deleting, setDeleting] = useState(false)

  // 搜索输入防抖(300ms)
  useEffect(() => {
    const timer = setTimeout(() => {
      if (searchInput.trim() !== searchQuery) {
        setPage(1)
        setSearchQuery(searchInput.trim())
      }
    }, 300)
    return () => clearTimeout(timer)
  }, [searchInput, searchQuery])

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
    if (!canWrite || !deleteTarget) return
    setDeleting(true)
    try {
      await taskExecutionApi.delete(deleteTarget.execution_id)
      toast.success(t('automation.common.deleteSuccess'))
      dispatchExecutionChanged()
    } catch (err) {
      if (err instanceof ApiError && err.code === 404) {
        toast.success(t('automation.history.alreadyDeleted'))
        dispatchExecutionChanged()
      } else {
        toast.error(err instanceof Error ? err.message : t('automation.common.deleteFailed'))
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
          placeholder={t('automation.history.searchPlaceholder')}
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
            onClick={function selectStatus() {
              setPage(1)
              setStatusFilter(opt.value)
            }}
            className={`px-3 py-1 text-xs rounded-md cursor-pointer transition-colors ${
              statusFilter === opt.value
                ? 'bg-background text-foreground shadow-sm font-medium'
                : 'text-muted-foreground hover:text-foreground'
            }`}
          >
            {t(opt.key)}
          </button>
        ))}
      </div>
      {/* 触发方式筛选 */}
      <div className="inline-flex rounded-lg border bg-muted p-0.5">
        {TRIGGER_FILTERS.map((opt) => (
          <button
            key={opt.value}
            onClick={function selectTrigger() {
              setPage(1)
              setTriggerFilter(opt.value)
            }}
            className={`px-3 py-1 text-xs rounded-md cursor-pointer transition-colors ${
              triggerFilter === opt.value
                ? 'bg-background text-foreground shadow-sm font-medium'
                : 'text-muted-foreground hover:text-foreground'
            }`}
          >
            {t(opt.key)}
          </button>
        ))}
      </div>
      <span className="text-xs text-muted-foreground ml-auto">
        {loading ? t('common.loading') : t('automation.history.total', { count: total })}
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
          {t('automation.history.page', { page, totalPages, total })}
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
        <div className="text-center py-16 text-muted-foreground">{t('common.loading')}</div>
      </div>
    )
  }

  if (executions.length === 0) {
    return (
      <div className="space-y-4">
        {renderFilters()}
        <div className="text-center py-16 text-muted-foreground">
          <p>{t('automation.history.empty')}</p>
          <p className="text-xs mt-1">{t('automation.history.emptyHint')}</p>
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
                      <span className="text-sm font-medium truncate">{exec.task_name || t('automation.history.unknownTask')}</span>
                      <span
                        className={`text-xs px-1.5 py-0.5 rounded ${config.color} bg-muted`}
                      >
                        {t(config.key)}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {exec.trigger_type === 'manual' ? t('automation.trigger.manual') : t('automation.trigger.auto')}
                      </span>
                    </div>
                    <div className="text-xs text-muted-foreground mt-0.5">
                      {formatDateTime(exec.started_at)}
                      {exec.finished_at && ` · ${t('automation.history.durationLabel', { duration: durationText(exec.started_at, exec.finished_at) })}`}
                      {exec.error && (
                        <span className="text-destructive ml-1">· {exec.error.slice(0, 50)}</span>
                      )}
                    </div>
                  </div>

                  {/* 删除按钮(hover显示; 仅写码显示) */}
                  {canWrite && (
                    <button
                      onClick={(e) => handleDeleteClick(exec, e)}
                      className="p-1.5 rounded cursor-pointer opacity-0 group-hover:opacity-100 hover:bg-destructive/10 hover:text-destructive transition-all"
                      title={t('common.delete')}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      ))}

      {renderPagination()}

      {/* 删除确认弹窗 */}
      {canWrite && (
        <ConfirmDialog
          open={deleteTarget !== null}
          onOpenChange={(open) => !open && setDeleteTarget(null)}
          description={t('automation.history.deleteConfirm', {
            name: deleteTarget?.task_name || t('automation.history.unknownTask'),
          })}
          loading={deleting}
          onConfirm={confirmDelete}
        />
      )}
    </div>
  )
}
