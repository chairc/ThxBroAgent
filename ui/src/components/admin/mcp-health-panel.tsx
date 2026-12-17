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

import { useCallback, useEffect, useState, type CSSProperties } from 'react'
import { deferTask } from '@/lib/ui/defer'
import { Activity } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { adminApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { useMotion } from '@/providers/motion-provider'
import type { AdminMCPServerHealthData, AdminMCPServerHealthItem } from '@/lib/api/types'

/**
 * MCP服务健康与延迟视图(E5)
 *
 * 数据口径: 本副本进程内采集(api多副本各自统计),跨副本聚合以Prometheus为准;
 * 展示成功率/窗口p95/最大耗时/最近失败原因,支撑"哪个服务慢、为什么失败"的排障。
 */

const STATE_META: Record<
  AdminMCPServerHealthItem['state'],
  { label: MessageKey; className: string }
> = {
  ok: {
    label: 'admin.integrations.health.state.ok',
    className: 'border-success-500/30 text-success-600 bg-success-500/5',
  },
  degraded: {
    label: 'admin.integrations.health.state.degraded',
    className: 'border-warning-500/30 text-warning-600 bg-warning-500/5',
  },
  unreachable: {
    label: 'admin.integrations.health.state.unreachable',
    className: 'border-destructive/30 text-destructive bg-destructive/5',
  },
  circuit_open: {
    label: 'admin.integrations.health.state.circuitOpen',
    className: 'border-destructive/30 text-destructive bg-destructive/5',
  },
  unknown: { label: 'admin.integrations.health.state.unknown', className: 'text-muted-foreground' },
}

const FAILURE_LABELS: Record<string, MessageKey> = {
  timeout: 'admin.integrations.health.failure.timeout',
  error: 'admin.integrations.health.failure.error',
  auth_expired: 'admin.integrations.health.failure.authExpired',
  busy: 'admin.integrations.health.failure.busy',
  circuit_open: 'admin.integrations.health.failure.circuitOpen',
}

function formatRate(rate: number | null): string {
  return rate === null ? '-' : `${Math.round(rate * 100)}%`
}

function formatMs(value: number | null): string {
  return value === null ? '-' : `${Math.round(value)}ms`
}

function formatTime(timestamp: number | null): string {
  return timestamp === null ? '-' : new Date(timestamp * 1000).toLocaleTimeString()
}

export function MCPServerHealthPanel() {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [data, setData] = useState<AdminMCPServerHealthData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setData(await adminApi.getMCPServerHealth())
    } catch (err) {
      const message = err instanceof Error ? err.message : t('admin.integrations.health.loadFailed')
      setError(message)
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }, [t])

  useEffect(() => {
    deferTask(load)
  }, [load])

  const { refreshing, refresh } = useRefresh(load)

  return (
    <div className="rounded-lg border bg-card">
      <div className="flex items-center justify-between gap-3 px-4 py-3 border-b">
        <div className="flex items-center gap-2">
          <Activity className="h-4 w-4 text-muted-foreground" />
          <span className="text-sm font-medium">{t('admin.integrations.health.title')}</span>
          <span className="text-xs text-muted-foreground">
            {t('admin.integrations.health.scope', {
              replica: data ? `(${data.replica})` : '',
            })}
          </span>
        </div>
        <Button size="sm" variant="ghost" onClick={() => void refresh()} disabled={loading || refreshing}>
          <RefreshIcon spinning={refreshing} className="h-3.5 w-3.5" />
          {t('admin.integrations.common.refresh')}
        </Button>
      </div>

      <RefreshableContent refreshing={refreshing && data !== null}>
      {error ? (
        <div className={cn('flex flex-col items-center gap-2 px-4 py-6 text-sm text-destructive', motionEnabled && 'motion-fade-up')}>
          <p>{error}</p>
          <Button size="sm" variant="outline" className="cursor-pointer" onClick={() => void load()}>
            {t('common.retry')}
          </Button>
        </div>
      ) : !data || data.servers.length === 0 ? (
        <p className={cn('px-4 py-6 text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
          {loading
            ? t('admin.integrations.health.loading')
            : t('admin.integrations.health.empty')}
        </p>
      ) : (
        <div className={cn('overflow-x-auto', motionEnabled && 'motion-fade-up')}>
          <table className="w-full text-xs">
            <thead className="text-muted-foreground">
              <tr className="border-b">
                <th className="text-left font-medium px-4 py-2">
                  {t('admin.integrations.health.table.service')}
                </th>
                <th className="text-left font-medium px-2 py-2">
                  {t('admin.integrations.health.table.state')}
                </th>
                <th className="text-left font-medium px-2 py-2">
                  {t('admin.integrations.health.table.successRate')}
                </th>
                <th className="text-left font-medium px-2 py-2">
                  {t('admin.integrations.health.table.latency')}
                </th>
                <th className="text-left font-medium px-2 py-2">
                  {t('admin.integrations.health.table.calls')}
                </th>
                <th className="text-left font-medium px-2 py-2">
                  {t('admin.integrations.health.table.toolsAndConcurrency')}
                </th>
                <th className="text-left font-medium px-2 py-2">
                  {t('admin.integrations.health.table.lastFailure')}
                </th>
              </tr>
            </thead>
            <tbody>
              {data.servers.map((server, index) => {
                const meta = STATE_META[server.state]
                return (
                  <tr
                    key={server.server_name}
                    className={cn('border-b last:border-0', motionEnabled && 'motion-list-item')}
                    style={
                      motionEnabled
                        ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                        : undefined
                    }
                  >
                    <td className="px-4 py-2 font-medium">{server.server_name}</td>
                    <td className="px-2 py-2">
                      <Badge variant="outline" className={meta.className}>
                        {t(meta.label)}
                      </Badge>
                    </td>
                    <td className="px-2 py-2">{formatRate(server.success_rate)}</td>
                    <td className="px-2 py-2">
                      {formatMs(server.avg_latency_ms)} / {formatMs(server.p95_latency_ms)} /{' '}
                      {formatMs(server.max_latency_ms)}
                      <span className="text-muted-foreground ml-1">(n={server.sample_count})</span>
                    </td>
                    <td className="px-2 py-2">
                      {server.calls_total} ({server.calls_failed})
                    </td>
                    <td className="px-2 py-2">
                      {server.tool_count ?? '-'} /{' '}
                      {server.max_concurrency ?? t('admin.integrations.health.defaultConcurrency')}
                    </td>
                    <td className="px-2 py-2">
                      {server.last_failure_status ? (
                        <Tooltip>
                          <TooltipTrigger asChild>
                            <span className="cursor-help">
                              {FAILURE_LABELS[server.last_failure_status]
                                ? t(FAILURE_LABELS[server.last_failure_status])
                                : server.last_failure_status}
                              <span className="text-muted-foreground ml-1">
                                {formatTime(server.last_failure_at)}
                              </span>
                            </span>
                          </TooltipTrigger>
                          <TooltipContent className="max-w-xs break-all">
                            {server.last_failure_message ||
                              t('admin.integrations.health.noErrorSummary')}
                          </TooltipContent>
                        </Tooltip>
                      ) : (
                        <span className="text-muted-foreground">-</span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      </RefreshableContent>
    </div>
  )
}
