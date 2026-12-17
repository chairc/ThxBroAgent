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

import type { CSSProperties } from 'react'
import { useRouter } from 'next/navigation'
import {
  AlertCircle,
  FileText,
  Inbox,
  XCircle,
} from 'lucide-react'

import { SessionStatusBadge } from '@/components/tasks/session-status-badge'
import { AssetNoPermission } from '@/components/asset-permission-gate'
import { useAssetPermission } from '@/hooks/use-asset-permission'
import { Button } from '@/components/ui/button'
import { PageHeader } from '@/components/ui/page-header'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { useRefresh } from '@/hooks/use-refresh'
import { useTaskLedger } from '@/hooks/use-task-ledger'
import { useUiFeatures } from '@/hooks/use-ui-features'
import type { TaskLedgerItem } from '@/lib/api'
import { TASK_TYPE_CONFIG } from '@/lib/labels/task-type'
import { formatRelativeDate } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'
import { useI18n } from '@/i18n/provider'
import { formatNumber } from '@/i18n/format'

/** 运行中任务的自动刷新间隔(与账本其他视图共用同一份轮询) */
const AUTO_REFRESH_MS = 15_000

function formatSize(size: number): string {
  if (!size) return ''
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

/**
 * P1-2 线索来源标签
 *
 * 与左栏任务类型共用 lib/task-type 的图标与文案; 有来源会话(子任务/分叉)时
 * 可一键回跳, 其余来源(手动/Bot/自动化)只做标注, 避免造出第二个列表入口。
 */
function OriginBadge({ item, onOpen }: { item: TaskLedgerItem; onOpen: (id: string) => void }) {
  const { t } = useI18n()
  const config = item.origin ? TASK_TYPE_CONFIG[item.origin] : undefined
  if (!config) return null
  const Icon = config.icon
  const label = item.origin_label || t(config.labelKey)
  const target = item.origin_from_session_id
  const base = 'inline-flex items-center gap-1 rounded-full bg-muted px-1.5 py-0.5 text-xs text-muted-foreground'
  if (!target) {
    return (
      <span className={base} data-testid="ledger-origin">
        <Icon className="h-3 w-3" />
        {label}
      </span>
    )
  }
  return (
    <button
      type="button"
      title={t('tasks.origin.backToSource')}
      className={`${base} cursor-pointer transition-colors hover:bg-accent`}
      data-testid="ledger-origin"
      onClick={(e) => {
        e.stopPropagation()
        onOpen(target)
      }}
    >
      <Icon className="h-3 w-3" />
      {label}
    </button>
  )
}

function WorkerSummary({
  workers,
  onOpen,
}: {
  workers: NonNullable<TaskLedgerItem['workers']>
  onOpen: (id: string) => void
}) {
  const { t } = useI18n()
  const headline = workers.waiting > 0
    ? t('tasks.workers.waiting', { count: workers.waiting })
    : workers.running > 0
      ? t('tasks.workers.running', { count: workers.running })
      : t('tasks.workers.allDone')
  const hidden = workers.total - workers.items.length
  return (
    <details className="border-t px-4 py-2 text-xs" data-testid="ledger-workers">
      <summary className="cursor-pointer select-none text-muted-foreground">
        {t('tasks.workers.summary', {
          completed: workers.completed,
          total: workers.total,
          headline,
        })}
      </summary>
      <ul className="mt-2 flex flex-col gap-1">
        {workers.items.map((worker) => (
          <li key={worker.session_id}>
            <button
              type="button"
              onClick={() => onOpen(worker.session_id)}
              className="flex w-full items-center gap-2 rounded px-1 py-1 text-left transition-colors hover:bg-accent/40"
            >
              <SessionStatusBadge status={worker.status} />
              <span className="min-w-0 flex-1 truncate">{worker.title}</span>
              {worker.latest_message && (
                <span className="hidden max-w-[45%] truncate text-muted-foreground sm:inline">
                  {worker.latest_message}
                </span>
              )}
            </button>
          </li>
        ))}
      </ul>
      {hidden > 0 && (
        <p className="mt-1 text-muted-foreground">{t('tasks.workers.hidden', { count: hidden })}</p>
      )}
    </details>
  )
}

function TaskRow({
  item,
  onOpen,
  showSignals,
  showOrigin,
  motionIndex,
}: {
  item: TaskLedgerItem
  onOpen: (id: string) => void
  showSignals: boolean
  showOrigin: boolean
  motionIndex?: number
}) {
  // 原因只在"仍在等待"时展示; 失败摘要由后端保证仅失败轮次存在
  const { t } = useI18n()
  const waitReason = showSignals && item.status === 'waiting' ? item.wait_reason : undefined
  const failureSummary = showSignals ? item.failure_summary : undefined
  return (
    <li
      className={motionIndex !== undefined ? 'motion-list-item' : undefined}
      style={
        motionIndex !== undefined
          ? ({ '--motion-index': String(Math.min(motionIndex, 7)) } as CSSProperties)
          : undefined
      }
    >
      <div className="rounded-lg border bg-card">
        {/* 用非 button 容器承载整行点击: 行内还有"回到来源任务"按钮, 嵌套 button 会产生非法 HTML */}
        <div
          role="button"
          tabIndex={0}
          onClick={() => onOpen(item.session_id)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault()
              onOpen(item.session_id)
            }
          }}
          className="w-full cursor-pointer rounded-lg px-4 py-3 text-left transition-colors hover:bg-accent/40"
        >
          <div className="flex items-start gap-3">
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <SessionStatusBadge status={item.status} />
                {showOrigin && <OriginBadge item={item} onOpen={onOpen} />}
                {item.project_name && (
                  <span className="truncate rounded bg-muted px-1.5 py-0.5 text-xs text-muted-foreground">
                    {item.project_name}
                  </span>
                )}
                {item.unread_message_count > 0 && (
                  <span className="rounded-full bg-primary px-1.5 py-0.5 text-xs text-primary-foreground">
                    {t('tasks.item.newMessages', { count: item.unread_message_count })}
                  </span>
                )}
              </div>
              <p className="mt-1 truncate text-sm font-medium">{item.title}</p>
              {item.latest_message && (
                <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">{item.latest_message}</p>
              )}
              {waitReason && (
                <p
                  data-testid="ledger-wait-reason"
                  className="mt-1 flex items-start gap-1 text-xs text-warning-600"
                >
                  <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />
                  <span className="line-clamp-2">{t('tasks.item.waitReason', { reason: waitReason })}</span>
                </p>
              )}
              {failureSummary && (
                <p
                  data-testid="ledger-failure-summary"
                  className="mt-1 flex items-start gap-1 text-xs text-destructive"
                >
                  <XCircle className="mt-0.5 h-3 w-3 shrink-0" />
                  <span className="line-clamp-2">{t('tasks.item.failureSummary', { summary: failureSummary })}</span>
                </p>
              )}
            </div>
            <div className="flex shrink-0 flex-col items-end gap-1 text-xs text-muted-foreground">
              <span>{formatRelativeDate(item.latest_message_at ?? item.updated_at ?? '')}</span>
              {item.file_count > 0 && (
                <span className="inline-flex items-center gap-1">
                  <FileText className="h-3 w-3" />
                  {t('tasks.item.artifacts', { count: item.file_count })}
                </span>
              )}
            </div>
          </div>
        </div>
        {item.workers && <WorkerSummary workers={item.workers} onOpen={onOpen} />}
      </div>
    </li>
  )
}

function SectionEmpty({ text, motion }: { text: string; motion?: boolean }) {
  return (
    <div
      className={`flex flex-col items-center gap-2 rounded-lg border border-dashed px-4 py-8 text-sm text-muted-foreground${motion ? ' motion-fade-up' : ''}`}
    >
      <Inbox className="h-5 w-5" />
      {text}
    </div>
  )
}

/**
 * 任务总览(助理层P0)
 *
 * 对标 TRAE 宝的"进度与成果统一汇总": 把跨会话的进行中任务、最近完成与工作产物
 * 聚合到一屏, 每条可跳回原会话。只读页面, 不改变任何执行状态。
 *
 * 开关关闭时后端返回 404, 本页展示未启用提示(直接输入 URL 的兜底)。
 */
export function TaskLedgerView() {
  const router = useRouter()
  const { enabled: motionEnabled } = useMotion()
  const uiFeatures = useUiFeatures()
  const { t, locale } = useI18n()
  const { canRead } = useAssetPermission('asset.task.overview.read')
  const { data, loading, disabled, refresh: refreshLedger } = useTaskLedger({
    recent: 12,
    artifacts: 20,
    enabled: canRead,
    intervalMs: AUTO_REFRESH_MS,
    errorMessage: t('tasks.loadFailed'),
  })
  // 手动刷新统一走 useRefresh: 动效开启时保证反馈时长, 关闭时直接等待请求完成
  const { refreshing, refresh } = useRefresh(refreshLedger)

  if (!canRead) {
    return <AssetNoPermission />
  }

  const openSession = (sessionId: string) => router.push(`/sessions/${sessionId}`)

  return (
    <div className="flex h-full flex-col">
      <PageHeader
        title={t('tasks.page.title')}
        description={t('tasks.page.description')}
        actions={
          <Button
            variant="ghost"
            size="sm"
            className="ml-auto shrink-0"
            disabled={refreshing}
            onClick={() => void refresh()}
          >
            <RefreshIcon spinning={refreshing} className="h-4 w-4" />
            {t('tasks.actions.refresh')}
          </Button>
        }
      />

      <RefreshableContent
        refreshing={refreshing}
        className="flex-1 min-h-0"
        contentClassName="h-full overflow-y-auto px-6 py-4"
      >
        {loading ? (
          <p className="py-8 text-center text-sm text-muted-foreground">{t('tasks.loading')}</p>
        ) : disabled ? (
          <SectionEmpty text={t('tasks.disabled')} />
        ) : !data ? (
          <SectionEmpty text={t('tasks.empty')} motion={motionEnabled} />
        ) : (
          <div className="flex flex-col gap-6">
            {/* 概要 */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {([
                { labelKey: 'tasks.summary.active', value: data.counts.active },
                { labelKey: 'tasks.summary.waiting', value: data.counts.waiting },
                { labelKey: 'tasks.summary.recent', value: data.counts.recent },
                { labelKey: 'tasks.summary.artifacts', value: data.counts.artifacts },
              ] as const).map((card) => (
                <div key={card.labelKey} className="rounded-lg border bg-card px-4 py-3">
                  <p className="text-xs text-muted-foreground">{t(card.labelKey)}</p>
                  <p className="mt-1 text-2xl font-semibold tabular-nums">
                    {formatNumber(card.value, locale)}
                  </p>
                </div>
              ))}
            </div>

            {/* 进行中 */}
            <div className="flex flex-col gap-2">
              <h2 className="text-sm font-medium">{t('tasks.section.active')}</h2>
              {data.running.length === 0 ? (
                <SectionEmpty text={t('tasks.empty.active')} motion={motionEnabled} />
              ) : (
                <ul className="flex flex-col gap-2">
                  {data.running.map((item, index) => (
                    <TaskRow
                      key={item.session_id}
                      item={item}
                      onOpen={openSession}
                      showSignals={uiFeatures.ledger_signals}
                      showOrigin={uiFeatures.session_origin_labels}
                      motionIndex={motionEnabled ? index : undefined}
                    />
                  ))}
                </ul>
              )}
            </div>

            {/* 最近完成 */}
            <div className="flex flex-col gap-2">
              <h2 className="text-sm font-medium">{t('tasks.section.recent')}</h2>
              {data.recent.length === 0 ? (
                <SectionEmpty text={t('tasks.empty.recent')} motion={motionEnabled} />
              ) : (
                <ul className="flex flex-col gap-2">
                  {data.recent.map((item, index) => (
                    <TaskRow
                      key={item.session_id}
                      item={item}
                      onOpen={openSession}
                      showSignals={uiFeatures.ledger_signals}
                      showOrigin={uiFeatures.session_origin_labels}
                      motionIndex={motionEnabled ? index : undefined}
                    />
                  ))}
                </ul>
              )}
            </div>

            {/* 工作产物 */}
            <div className="flex flex-col gap-2">
              <h2 className="text-sm font-medium">{t('tasks.section.artifacts')}</h2>
              {data.artifacts.length === 0 ? (
                <SectionEmpty text={t('tasks.empty.artifacts')} motion={motionEnabled} />
              ) : (
                <ul className="grid gap-2 sm:grid-cols-2">
                  {data.artifacts.map((artifact, index) => (
                    <li
                      key={`${artifact.session_id}-${artifact.file_id}`}
                      className={motionEnabled ? 'motion-list-item' : undefined}
                      style={
                        motionEnabled
                          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                          : undefined
                      }
                    >
                      <button
                        type="button"
                        onClick={() => openSession(artifact.session_id)}
                        className="flex w-full items-center gap-3 rounded-lg border bg-card px-3 py-2 text-left transition-colors hover:bg-accent/40"
                      >
                        <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm">{artifact.filename}</p>
                          <p className="truncate text-xs text-muted-foreground">
                            {artifact.session_title}
                            {artifact.size > 0 ? ` · ${formatSize(artifact.size)}` : ''}
                          </p>
                        </div>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </RefreshableContent>
    </div>
  )
}
