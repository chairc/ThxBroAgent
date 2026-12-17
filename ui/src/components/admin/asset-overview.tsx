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

import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { Search } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { adminApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type {
  AdminAssetOverview,
  AdminAssetOwnerItem,
  AdminAssetTypeSummary,
  UserRole,
} from '@/lib/api/types'

const PAGE_SIZE = 20

const ROLE_LABELS: Record<UserRole, MessageKey> = {
  super_admin: 'admin.system.role.superAdmin',
  admin: 'admin.system.role.admin',
  user: 'admin.system.role.user',
}

const ROLE_FILTERS: { value: UserRole | 'all'; labelKey: MessageKey }[] = [
  { value: 'all', labelKey: 'admin.system.role.all' },
  { value: 'super_admin', labelKey: 'admin.system.role.superAdmin' },
  { value: 'admin', labelKey: 'admin.system.role.admin' },
  { value: 'user', labelKey: 'admin.system.role.user' },
]

/** 类型维度汇总卡片(顺序即展示顺序) */
const SUMMARY_CARDS: { key: keyof AdminAssetTypeSummary; labelKey: MessageKey; hintKey?: MessageKey }[] = [
  {
    key: 'bots_total',
    labelKey: 'admin.system.assets.summary.bots',
    hintKey: 'admin.system.assets.summary.botsHint',
  },
  { key: 'mcp_servers', labelKey: 'admin.system.assets.summary.mcp' },
  { key: 'a2a_servers', labelKey: 'admin.system.assets.summary.a2a' },
  {
    key: 'skills_personal',
    labelKey: 'admin.system.assets.summary.personalSkills',
    hintKey: 'admin.system.assets.summary.personalSkillsHint',
  },
  {
    key: 'inbound_clients',
    labelKey: 'admin.system.assets.inbound',
    hintKey: 'admin.system.assets.inboundHint',
  },
]

/** 属主维度表格列 */
const OWNER_COLUMNS: { key: keyof AdminAssetOwnerItem; labelKey: MessageKey }[] = [
  { key: 'bots_private', labelKey: 'admin.system.assets.col.privateBots' },
  { key: 'bots_team', labelKey: 'admin.system.assets.col.teamBots' },
  { key: 'bots_public', labelKey: 'admin.system.assets.col.publicBots' },
  { key: 'mcp_servers', labelKey: 'admin.system.assets.col.mcp' },
  { key: 'a2a_servers', labelKey: 'admin.system.assets.col.a2a' },
  { key: 'skills_personal', labelKey: 'admin.system.assets.col.skills' },
  { key: 'inbound_clients', labelKey: 'admin.system.assets.inbound' },
]

/**
 * 管理端「资产总览」（仅超级管理员）
 *
 * 把原先分散在服务使用情况(MCP/A2A)、Bot管理(scope=all)、
 * 技能管理/审核页的资产盘点合并为一屏：
 * - 类型维度: 全平台各类资产总量；
 * - 属主维度: 分页展示每个用户的各类资产数。
 *
 * 只展示计数与用户基础信息，不含资产URL、密钥或凭证；
 * 接口侧仅超管可访问，非超管直接 403，入口也不可见。
 */
export function AssetOverview() {
  const { t } = useI18n()
  const { can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const canRead = can('admin.asset.overview.read')
  const [data, setData] = useState<AdminAssetOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [page, setPage] = useState(1)
  const [searchInput, setSearchInput] = useState('')
  const [searchQuery, setSearchQuery] = useState('')
  const [roleFilter, setRoleFilter] = useState<UserRole | 'all'>('all')
  /** 请求序号(竞态守卫: 搜索/翻页并发时仅最新响应可落地) */
  const seqRef = useRef(0)

  const load = useCallback(async (targetPage: number) => {
    if (!canRead) {
      setLoading(false)
      return
    }
    const seq = ++seqRef.current
    setLoading(true)
    setError(null)
    try {
      const result = await adminApi.getAssetOverview({
        page: targetPage,
        pageSize: PAGE_SIZE,
        search: searchQuery || undefined,
        role: roleFilter === 'all' ? undefined : roleFilter,
      })
      if (seq !== seqRef.current) return
      setData(result)
    } catch (e) {
      if (seq !== seqRef.current) return
      setError(e instanceof Error ? e.message : t('admin.system.assets.loadFailed'))
    } finally {
      if (seq === seqRef.current) setLoading(false)
    }
  }, [canRead, searchQuery, roleFilter, t])

  // 搜索输入防抖(300ms), 与用户管理保持一致
  useEffect(() => {
    const timer = setTimeout(() => setSearchQuery(searchInput.trim()), 300)
    return () => clearTimeout(timer)
  }, [searchInput])

  // 筛选条件变化回到第1页重新加载
  useEffect(() => {
    if (!canRead) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 筛选变化时重置页码并拉取
    setPage(1)
    void load(1)
  }, [canRead, load])

  const { refreshing, refresh } = useRefresh(useCallback(() => load(page), [load, page]))

  const summary = data?.summary
  const pagination = data?.pagination
  const roleLabel = useMemo(() => {
    const matched = ROLE_FILTERS.find((r) => r.value === roleFilter)
    return matched ? t(matched.labelKey) : t('admin.system.role.all')
  }, [roleFilter, t])

  const handlePageChange = (target: number) => {
    if (loading) return
    const totalPages = pagination?.total_pages ?? 1
    if (target < 1 || target > totalPages) return
    setPage(target)
    void load(target)
  }

  if (!canRead) {
    return (
      <div className="space-y-4">
        <div>
          <h3 className="text-base font-medium">{t('admin.system.assets.title')}</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {t('admin.system.assets.description')}
          </p>
        </div>
        <p className="py-12 text-center text-sm text-muted-foreground">
          {t('admin.system.assets.noReadPermission')}
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-medium">{t('admin.system.assets.title')}</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {t('admin.system.assets.description')}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder={t('admin.system.assets.searchPlaceholder')}
              className="h-9 w-64 pl-8"
            />
          </div>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="sm" className="cursor-pointer focus-visible:ring-0">
                {roleLabel}
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start">
              {ROLE_FILTERS.map((option) => (
                <DropdownMenuItem
                  key={option.value}
                  className="cursor-pointer"
                  onClick={() => setRoleFilter(option.value)}
                >
                  {t(option.labelKey)}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
          <Button
            variant="outline"
            size="sm"
            disabled={loading || refreshing}
            onClick={() => void refresh()}
          >
            <RefreshIcon spinning={refreshing} className="mr-1 h-4 w-4" />
            {t('admin.system.assets.refresh')}
          </Button>
        </div>
      </div>

      <RefreshableContent
        refreshing={refreshing && data !== null}
        className="space-y-4"
      >
      {/* 类型维度汇总 */}
      {summary && (
        <div className={cn('grid grid-cols-2 gap-3 md:grid-cols-5', motionEnabled && 'motion-fade-up')}>
          {SUMMARY_CARDS.map((card, index) => (
            <div
              key={card.key}
              className={cn('rounded-lg border bg-card p-3', motionEnabled && 'motion-list-item')}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                  : undefined
              }
            >
              <div className="text-xs text-muted-foreground">{t(card.labelKey)}</div>
              <div className="mt-1 text-2xl font-semibold tabular-nums">
                {summary[card.key]}
              </div>
              {card.hintKey && (
                <div className="text-[11px] text-muted-foreground">{t(card.hintKey)}</div>
              )}
            </div>
          ))}
        </div>
      )}

      {loading && !data ? (
        <p className={cn('py-12 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('common.loading')}</p>
      ) : error ? (
        <div className={cn('flex flex-col items-center gap-2 py-12 text-sm text-destructive', motionEnabled && 'motion-fade-up')}>
          <p>{error}</p>
          <Button variant="outline" size="sm" onClick={() => void load(page)}>{t('common.retry')}</Button>
        </div>
      ) : data ? (
        <div className={cn('overflow-x-auto rounded-lg border', motionEnabled && 'motion-fade-up')}>
          <table className="w-full min-w-[900px] text-sm">
            <thead className="bg-muted/50 text-xs text-muted-foreground">
              <tr>
                <th className="px-3 py-2 text-left font-medium">{t('admin.system.assets.table.user')}</th>
                <th className="px-3 py-2 text-left font-medium">{t('admin.system.assets.table.role')}</th>
                {OWNER_COLUMNS.map((column) => (
                  <th key={column.key} className="px-3 py-2 text-right font-medium">
                    {t(column.labelKey)}
                  </th>
                ))}
                <th className="px-3 py-2 text-right font-medium">{t('admin.system.assets.table.total')}</th>
              </tr>
            </thead>
            <tbody>
              {data.items.length === 0 ? (
                <tr>
                  <td
                    colSpan={OWNER_COLUMNS.length + 3}
                    className={cn('px-3 py-10 text-center text-muted-foreground', motionEnabled && 'motion-fade-up')}
                  >
                    {t('admin.system.assets.empty')}
                  </td>
                </tr>
              ) : (
                data.items.map((item, index) => (
                  <tr
                    key={item.user_id}
                    className={cn('border-t', motionEnabled && 'motion-list-item')}
                    style={
                      motionEnabled
                        ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                        : undefined
                    }
                  >
                    <td className="px-3 py-2">
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{item.display_name || item.username}</span>
                        {!item.is_active && (
                          <Badge variant="secondary">{t('admin.system.assets.disabled')}</Badge>
                        )}
                      </div>
                      <div className="text-xs text-muted-foreground">{item.username}</div>
                    </td>
                    <td className="px-3 py-2 text-xs text-muted-foreground">
                      {ROLE_LABELS[item.role] ? t(ROLE_LABELS[item.role]) : item.role}
                    </td>
                    {OWNER_COLUMNS.map((column) => {
                      const value = Number(item[column.key])
                      return (
                        <td
                          key={column.key}
                          className={`px-3 py-2 text-right tabular-nums ${value > 0 ? '' : 'text-muted-foreground'}`}
                        >
                          {value > 0 ? value : '-'}
                        </td>
                      )
                    })}
                    <td className="px-3 py-2 text-right font-medium tabular-nums">{item.total}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      ) : null}

      {pagination && pagination.total > 0 && (
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>
            {t('admin.system.assets.pagination', {
              total: pagination.total,
              page: pagination.page,
              pages: Math.max(pagination.total_pages, 1),
            })}
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={loading || page <= 1}
              onClick={() => handlePageChange(page - 1)}
            >
              {t('admin.system.assets.prevPage')}
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={loading || page >= (pagination.total_pages ?? 1)}
              onClick={() => handlePageChange(page + 1)}
            >
              {t('admin.system.assets.nextPage')}
            </Button>
          </div>
        </div>
      )}
      </RefreshableContent>
    </div>
  )
}
