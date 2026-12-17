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

import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import { ArrowRightLeft, Power, Search } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { adminApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { playContentEnter } from '@/lib/ui/motion-transition'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import type { UserServiceUsageData, UserServiceUsageItem } from '@/lib/api/types'
import { TransferOwnershipDialog } from './transfer-ownership-dialog'

const PAGE_SIZE = 20

/** 时间戳(秒) → 本地可读时间 */
function formatTimestamp(value?: number | null): string {
  if (!value) return '—'
  return new Date(value * 1000).toLocaleString()
}

/** 健康状态文案映射(与后端 mcp_health.STATE_* 对齐) */
const HEALTH_LABEL_KEYS: Record<string, MessageKey> = {
  ok: 'admin.users.usage.health.ok',
  degraded: 'admin.users.usage.health.degraded',
  unreachable: 'admin.users.usage.health.unreachable',
  circuit_open: 'admin.users.usage.health.circuitOpen',
  unknown: 'admin.users.usage.health.unknown',
}

function healthBadge(
  item: UserServiceUsageItem,
  t: (key: MessageKey) => string,
) {
  if (item.kind === 'a2a') {
    return item.auth_configured ? (
      <Badge variant="outline">{t('admin.users.usage.authConfigured')}</Badge>
    ) : (
      <Badge variant="destructive">{t('admin.users.usage.notDelegatable')}</Badge>
    )
  }
  const state = item.health_state || 'unknown'
  const labelKey = HEALTH_LABEL_KEYS[state]
  const label = labelKey ? t(labelKey) : state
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
  const { t } = useI18n()
  const { can } = useAuth()
  const canRead = can('admin.server.overview.read')
  const canWriteMcp = can('admin.mcp.write')
  const canWriteA2a = can('admin.a2a.write')
  const { enabled: motionEnabled } = useMotion()
  /** 内容区容器: 切换 MCP / A2A 时播放入场过渡 */
  const contentRef = useRef<HTMLDivElement>(null)
  /** 上一次服务类型: 首次挂载不播放 */
  const previousKindRef = useRef<'mcp' | 'a2a'>('mcp')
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
    if (!canRead) {
      setLoading(false)
      return
    }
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
      toast.error(err instanceof Error ? err.message : t('admin.users.usage.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [canRead, kind, search, t])

  useEffect(() => {
    if (!canRead) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 进入页面时拉取第 1 页
    void load(1)
  }, [canRead, load])

  // 服务类型切换动效: 与后台其他子视图共用同一入场过渡
  useEffect(() => {
    if (previousKindRef.current === kind) return
    previousKindRef.current = kind
    if (!motionEnabled) return
    playContentEnter(contentRef.current)
  }, [kind, motionEnabled])

  const { refreshing, refresh } = useRefresh(useCallback(() => load(page), [load, page]))

  const items = data?.items ?? []
  const pagination = data?.pagination
  const kindLabel = kind === 'mcp' ? 'MCP' : 'A2A'
  const canToggleCurrent = kind === 'mcp' ? canWriteMcp : canWriteA2a

  /** 启停自建服务: 仅改启用状态, 配置与凭证不变 */
  const handleToggleEnabled = async (item: UserServiceUsageItem) => {
    if (!(item.kind === 'mcp' ? canWriteMcp : canWriteA2a)) return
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
      toast.success(t(
        result.enabled ? 'admin.users.usage.toggleEnabled' : 'admin.users.usage.toggleDisabled',
        { name: item.display_name || item.resource_id },
      ))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.users.usage.toggleFailed'))
    } finally {
      setBusyId(null)
    }
  }

  if (!canRead) {
    return (
      <div className="space-y-4">
        <p className="py-12 text-center text-sm text-muted-foreground">
          {t('admin.users.usage.noReadPermission')}
        </p>
      </div>
    )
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
            {t('admin.users.usage.tabMcp')}
          </Button>
          <Button
            variant={kind === 'a2a' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setKind('a2a')}
          >
            {t('admin.users.usage.tabA2a')}
          </Button>
        </div>
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="w-60 pl-8"
              placeholder={t('admin.users.usage.searchPlaceholder')}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter') void load(1)
              }}
            />
          </div>
          <Button variant="outline" size="icon" onClick={() => void refresh()} disabled={loading || refreshing}>
            <RefreshIcon spinning={refreshing} className="h-4 w-4" />
          </Button>
        </div>
      </div>
      <div ref={contentRef} className="flex flex-col gap-4">
      {!canToggleCurrent && (
        <p className="text-xs text-muted-foreground">{t('admin.users.usage.readonlyHint')}</p>
      )}

      <RefreshableContent refreshing={refreshing && data !== null}>
      {loading && !data ? (
        <p className="py-12 text-center text-sm text-muted-foreground">{t('common.loading')}</p>
      ) : items.length === 0 ? (
        <p className={cn('py-12 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
          {t('admin.users.usage.empty', { kind: kindLabel })}
        </p>
      ) : (
        <div className={cn('space-y-2', motionEnabled && 'motion-fade-up')}>
          {items.map((item, index) => (
            <div
              key={`${item.kind}:${item.resource_id}`}
              className={cn('rounded-lg border bg-card p-3', motionEnabled && 'motion-list-item')}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                  : undefined
              }
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  <span className="truncate font-medium">{item.display_name || item.resource_id}</span>
                  <Badge variant="outline">{item.auth_scheme}</Badge>
                  {item.enabled
                    ? <Badge>{t('admin.users.usage.enabled')}</Badge>
                    : <Badge variant="secondary">{t('admin.users.usage.disabled')}</Badge>}
                  {healthBadge(item, t)}
                </div>
                <div className="text-xs text-muted-foreground">
                  {t('admin.users.usage.owner', {
                    name: item.owner_display_name || item.owner_username || item.owner_user_id,
                  })}
                </div>
              </div>
              <div className="mt-1 truncate text-xs text-muted-foreground">
                {item.base_url || item.resource_id}
              </div>
              {item.kind === 'mcp' ? (
                <div className="mt-2 grid grid-cols-2 gap-1 text-xs text-muted-foreground sm:grid-cols-4">
                  <span>{t('admin.users.usage.calls', { count: item.calls_total ?? 0 })}</span>
                  <span>{t('admin.users.usage.failedCalls', { count: item.calls_failed ?? 0 })}</span>
                  <span>
                    {t('admin.users.usage.successRate', {
                      value: item.success_rate != null ? `${(item.success_rate * 100).toFixed(1)}%` : '—',
                    })}
                  </span>
                  <span>
                    {t('admin.users.usage.lastOk', { time: formatTimestamp(item.last_ok_at) })}
                  </span>
                  {item.last_failure_at ? (
                    <span className="col-span-2 sm:col-span-4 text-destructive">
                      {t('admin.users.usage.lastFailure', { time: formatTimestamp(item.last_failure_at) })}
                      {item.last_failure_message ? ` · ${item.last_failure_message}` : ''}
                    </span>
                  ) : null}
                </div>
              ) : (
                <div className="mt-2 text-xs text-muted-foreground">
                  {t('admin.users.usage.a2aNoMetrics')}
                </div>
              )}
              <div className="mt-2 flex items-center justify-end gap-2">
                {canToggleCurrent && (
                  <Button
                    variant="outline"
                    size="sm"
                    className="cursor-pointer"
                    disabled={busyId === `${item.kind}:${item.resource_id}`}
                    onClick={() => void handleToggleEnabled(item)}
                  >
                    <Power className="mr-1 h-3.5 w-3.5" />
                    {item.enabled ? t('admin.users.usage.disabled') : t('admin.users.usage.enabled')}
                  </Button>
                )}
                {canTransfer && (
                  <Button
                    variant="outline"
                    size="sm"
                    className="cursor-pointer"
                    onClick={() => setTransferItem(item)}
                  >
                    <ArrowRightLeft className="mr-1 h-3.5 w-3.5" />
                    {t('admin.users.usage.transfer')}
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
      </RefreshableContent>

      {pagination && pagination.total > 0 && (
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>
            {t('admin.users.pagination.pageInfoCompact', {
              total: pagination.total,
              page: pagination.page,
              pages: Math.max(pagination.total_pages, 1),
            })}
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={loading || pagination.page <= 1}
              onClick={() => void load(pagination.page - 1)}
            >
              {t('admin.users.pagination.prev')}
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={loading || pagination.page >= pagination.total_pages}
              onClick={() => void load(pagination.page + 1)}
            >
              {t('admin.users.pagination.next')}
            </Button>
          </div>
        </div>
      )}
      </div>

      <TransferOwnershipDialog
        open={transferItem !== null}
        onOpenChange={(open) => !open && setTransferItem(null)}
        assetLabel={t('admin.users.usage.assetLabel', {
          kind: transferItem?.kind === 'mcp' ? 'MCP' : 'A2A',
          name: transferItem?.display_name || transferItem?.resource_id || '',
        })}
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
