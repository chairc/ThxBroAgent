'use client'

import { useCallback, useEffect, useState } from 'react'
import { ArrowRightLeft, Power, RefreshCw, Search } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { adminApi } from '@/lib/api'
import type { UserServiceUsageData, UserServiceUsageItem } from '@/lib/api/types'
import { TransferOwnershipDialog } from './transfer-ownership-dialog'

const PAGE_SIZE = 20

/** 时间戳(秒) → 本地可读时间 */
function formatTimestamp(value?: number | null): string {
  if (!value) return '—'
  return new Date(value * 1000).toLocaleString()
}

/** 健康状态文案与徽标映射(与后端 mcp_health.STATE_* 对齐) */
const HEALTH_LABELS: Record<string, string> = {
  ok: '健康',
  degraded: '降级',
  unreachable: '不可达',
  circuit_open: '熔断',
  unknown: '未调用',
}

function healthBadge(item: UserServiceUsageItem) {
  if (item.kind === 'a2a') {
    return item.auth_configured ? (
      <Badge variant="outline">鉴权已配置</Badge>
    ) : (
      <Badge variant="destructive">不可委派</Badge>
    )
  }
  const state = item.health_state || 'unknown'
  const label = HEALTH_LABELS[state] ?? state
  if (state === 'ok') return <Badge>{label}</Badge>
  if (state === 'degraded') return <Badge variant="outline">{label}</Badge>
  if (state === 'unknown') return <Badge variant="secondary">{label}</Badge>
  return <Badge variant="destructive">{label}</Badge>
}

/**
 * 管理端「用户服务使用情况」
 *
 * 展示用户自建MCP/A2A服务: 所有者、启用状态、鉴权配置、
 * MCP本副本调用/失败/成功率与最近失败原因(A2A暂无per-server指标)。
 *
 * 入口: 管理员可直接启停; 所有权转移仅超级管理员(canTransfer)可见。
 */
export function UserServiceUsage({ canTransfer = false }: { canTransfer?: boolean }) {
  const [kind, setKind] = useState<'mcp' | 'a2a'>('mcp')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<UserServiceUsageData | null>(null)
  const [loading, setLoading] = useState(false)
  /** 正在启停的服务(禁用按钮防重复提交) */
  const [busyId, setBusyId] = useState<string | null>(null)
  /** 转移目标(非null时打开转移弹窗) */
  const [transferItem, setTransferItem] = useState<UserServiceUsageItem | null>(null)

  const load = useCallback(async (nextPage: number) => {
    setLoading(true)
    try {
      const result = await adminApi.listUserServiceUsage({
        kind,
        page: nextPage,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
      })
      setData(result)
      setPage(nextPage)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '加载用户服务使用情况失败')
    } finally {
      setLoading(false)
    }
  }, [kind, search])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 进入页面时拉取第 1 页
    void load(1)
  }, [load])

  const items = data?.items ?? []
  const pagination = data?.pagination

  /** 启停自建服务: 仅改启用状态, 配置与凭证不变 */
  const handleToggleEnabled = async (item: UserServiceUsageItem) => {
    const key = `${item.kind}:${item.resource_id}`
    setBusyId(key)
    try {
      const result = item.kind === 'mcp'
        ? await adminApi.setUserMcpServiceEnabled(item.resource_id, !item.enabled)
        : await adminApi.setUserA2AServiceEnabled(item.resource_id, !item.enabled)
      setData((prev) => prev
        ? {
            ...prev,
            items: prev.items.map((it) => (
              it.kind === item.kind && it.resource_id === item.resource_id
                ? { ...it, enabled: result.enabled }
                : it
            )),
          }
        : prev)
      toast.success(`${item.display_name || item.resource_id} 已${result.enabled ? '启用' : '停用'}`)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '更新启停状态失败')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Button
            variant={kind === 'mcp' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setKind('mcp')}
          >
            MCP 服务
          </Button>
          <Button
            variant={kind === 'a2a' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setKind('a2a')}
          >
            A2A 服务
          </Button>
        </div>
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="w-60 pl-8"
              placeholder="服务名/用户名/显示名/手机号"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter') void load(1)
              }}
            />
          </div>
          <Button variant="outline" size="icon" onClick={() => void load(page)} disabled={loading}>
            <RefreshCw className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {loading ? (
        <p className="py-12 text-center text-sm text-muted-foreground">加载中...</p>
      ) : items.length === 0 ? (
        <p className="py-12 text-center text-sm text-muted-foreground">
          暂无用户自建{kind === 'mcp' ? 'MCP' : 'A2A'}服务
        </p>
      ) : (
        <div className="space-y-2">
          {items.map((item) => (
            <div key={`${item.kind}:${item.resource_id}`} className="rounded-lg border bg-card p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  <span className="truncate font-medium">{item.display_name || item.resource_id}</span>
                  <Badge variant="outline">{item.auth_scheme}</Badge>
                  {item.enabled ? <Badge>启用</Badge> : <Badge variant="secondary">停用</Badge>}
                  {healthBadge(item)}
                </div>
                <div className="text-xs text-muted-foreground">
                  所有者: {item.owner_display_name || item.owner_username || item.owner_user_id}
                </div>
              </div>
              <div className="mt-1 truncate text-xs text-muted-foreground">
                {item.base_url || item.resource_id}
              </div>
              {item.kind === 'mcp' ? (
                <div className="mt-2 grid grid-cols-2 gap-1 text-xs text-muted-foreground sm:grid-cols-4">
                  <span>调用: {item.calls_total ?? 0}</span>
                  <span>失败: {item.calls_failed ?? 0}</span>
                  <span>
                    成功率: {item.success_rate != null ? `${(item.success_rate * 100).toFixed(1)}%` : '—'}
                  </span>
                  <span>最近成功: {formatTimestamp(item.last_ok_at)}</span>
                  {item.last_failure_at ? (
                    <span className="col-span-2 sm:col-span-4 text-destructive">
                      最近失败: {formatTimestamp(item.last_failure_at)}
                      {item.last_failure_message ? ` · ${item.last_failure_message}` : ''}
                    </span>
                  ) : null}
                </div>
              ) : (
                <div className="mt-2 text-xs text-muted-foreground">
                  A2A暂无per-server调用指标(系统级委派计数见Prometheus)
                </div>
              )}
              <div className="mt-2 flex items-center justify-end gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  className="cursor-pointer"
                  disabled={busyId === `${item.kind}:${item.resource_id}`}
                  onClick={() => void handleToggleEnabled(item)}
                >
                  <Power className="mr-1 h-3.5 w-3.5" />
                  {item.enabled ? '停用' : '启用'}
                </Button>
                {canTransfer && (
                  <Button
                    variant="outline"
                    size="sm"
                    className="cursor-pointer"
                    onClick={() => setTransferItem(item)}
                  >
                    <ArrowRightLeft className="mr-1 h-3.5 w-3.5" />
                    转移
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {pagination && pagination.total > 0 && (
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>
            共 {pagination.total} 条 · 第 {pagination.page}/{Math.max(pagination.total_pages, 1)} 页
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={loading || pagination.page <= 1}
              onClick={() => void load(pagination.page - 1)}
            >
              上一页
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={loading || pagination.page >= pagination.total_pages}
              onClick={() => void load(pagination.page + 1)}
            >
              下一页
            </Button>
          </div>
        </div>
      )}

      <TransferOwnershipDialog
        open={transferItem !== null}
        onOpenChange={(open) => !open && setTransferItem(null)}
        assetLabel={`${transferItem?.kind === 'mcp' ? 'MCP' : 'A2A'} 服务「${transferItem?.display_name || transferItem?.resource_id || ''}」`}
        onTransfer={async (toUserId) => {
          if (!transferItem) return
          if (transferItem.kind === 'mcp') {
            await adminApi.transferUserMcpServer(transferItem.resource_id, toUserId)
          } else {
            await adminApi.transferUserA2AServer(transferItem.resource_id, toUserId)
          }
          setTransferItem(null)
          await load(page)
        }}
      />
    </div>
  )
}
