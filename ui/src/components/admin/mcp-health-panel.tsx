import { useCallback, useEffect, useState } from 'react'
import { deferTask } from '@/lib/defer'
import { Activity, RefreshCw } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { adminApi } from '@/lib/api'
import type { AdminMCPServerHealthData, AdminMCPServerHealthItem } from '@/lib/api/types'

/**
 * MCP服务健康与延迟视图(E5)
 *
 * 数据口径: 本副本进程内采集(api多副本各自统计),跨副本聚合以Prometheus为准;
 * 展示成功率/窗口p95/最大耗时/最近失败原因,支撑"哪个服务慢、为什么失败"的排障。
 */

const STATE_META: Record<AdminMCPServerHealthItem['state'], { label: string; className: string }> = {
  ok: { label: '健康', className: 'border-emerald-500/30 text-emerald-600 bg-emerald-500/5' },
  degraded: { label: '降级', className: 'border-amber-500/30 text-amber-600 bg-amber-500/5' },
  unreachable: { label: '不可达', className: 'border-destructive/30 text-destructive bg-destructive/5' },
  circuit_open: { label: '熔断', className: 'border-destructive/30 text-destructive bg-destructive/5' },
  unknown: { label: '无数据', className: 'text-muted-foreground' },
}

const FAILURE_LABELS: Record<string, string> = {
  timeout: '调用超时',
  error: '调用异常',
  auth_expired: '凭证失效',
  busy: '并发排队超时',
  circuit_open: '熔断快速失败',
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
  const [data, setData] = useState<AdminMCPServerHealthData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setData(await adminApi.getMCPServerHealth())
    } catch (err) {
      const message = err instanceof Error ? err.message : '加载健康快照失败'
      setError(message)
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    deferTask(load)
  }, [load])

  return (
    <div className="rounded-lg border bg-card">
      <div className="flex items-center justify-between gap-3 px-4 py-3 border-b">
        <div className="flex items-center gap-2">
          <Activity className="h-4 w-4 text-muted-foreground" />
          <span className="text-sm font-medium">服务健康与延迟</span>
          <span className="text-xs text-muted-foreground">
            本副本口径{data ? `(${data.replica})` : ''},跨副本聚合看 Prometheus
          </span>
        </div>
        <Button size="sm" variant="ghost" onClick={load} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          刷新
        </Button>
      </div>

      {error ? (
        <div className="flex flex-col items-center gap-2 px-4 py-6 text-sm text-destructive">
          <p>{error}</p>
          <Button size="sm" variant="outline" className="cursor-pointer" onClick={() => void load()}>
            重试
          </Button>
        </div>
      ) : !data || data.servers.length === 0 ? (
        <p className="px-4 py-6 text-sm text-muted-foreground">
          {loading ? '采集数据加载中...' : '暂无采集数据(本副本尚未发生MCP调用或连接池未启用)'}
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="text-muted-foreground">
              <tr className="border-b">
                <th className="text-left font-medium px-4 py-2">服务</th>
                <th className="text-left font-medium px-2 py-2">状态</th>
                <th className="text-left font-medium px-2 py-2">成功率</th>
                <th className="text-left font-medium px-2 py-2">平均 / p95 / 最大</th>
                <th className="text-left font-medium px-2 py-2">调用(失败)</th>
                <th className="text-left font-medium px-2 py-2">工具数 / 并发上限</th>
                <th className="text-left font-medium px-2 py-2">最近失败</th>
              </tr>
            </thead>
            <tbody>
              {data.servers.map((server) => {
                const meta = STATE_META[server.state]
                return (
                  <tr key={server.server_name} className="border-b last:border-0">
                    <td className="px-4 py-2 font-medium">{server.server_name}</td>
                    <td className="px-2 py-2">
                      <Badge variant="outline" className={meta.className}>
                        {meta.label}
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
                      {server.tool_count ?? '-'} / {server.max_concurrency ?? '默认'}
                    </td>
                    <td className="px-2 py-2">
                      {server.last_failure_status ? (
                        <Tooltip>
                          <TooltipTrigger asChild>
                            <span className="cursor-help">
                              {FAILURE_LABELS[server.last_failure_status] || server.last_failure_status}
                              <span className="text-muted-foreground ml-1">
                                {formatTime(server.last_failure_at)}
                              </span>
                            </span>
                          </TooltipTrigger>
                          <TooltipContent className="max-w-xs break-all">
                            {server.last_failure_message || '无错误摘要'}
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
    </div>
  )
}
