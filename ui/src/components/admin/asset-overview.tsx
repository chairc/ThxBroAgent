'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { RefreshCw, Search } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { adminApi } from '@/lib/api'
import type {
  AdminAssetOverview,
  AdminAssetOwnerItem,
  AdminAssetTypeSummary,
  UserRole,
} from '@/lib/api/types'

const PAGE_SIZE = 20

const ROLE_LABELS: Record<UserRole, string> = {
  super_admin: '超级管理员',
  admin: '平台管理员',
  user: '普通用户',
}

const ROLE_FILTERS: { value: UserRole | 'all'; label: string }[] = [
  { value: 'all', label: '全部角色' },
  { value: 'super_admin', label: '超级管理员' },
  { value: 'admin', label: '平台管理员' },
  { value: 'user', label: '普通用户' },
]

/** 类型维度汇总卡片(顺序即展示顺序) */
const SUMMARY_CARDS: { key: keyof AdminAssetTypeSummary; label: string; hint?: string }[] = [
  { key: 'bots_total', label: 'Bot', hint: '私有 + 团队 + 公开' },
  { key: 'mcp_servers', label: '自建 MCP' },
  { key: 'a2a_servers', label: '自建 A2A' },
  { key: 'skills_personal', label: '个人技能', hint: '不含已归档' },
  { key: 'inbound_clients', label: '入站凭证', hint: '未吊销' },
]

/** 属主维度表格列 */
const OWNER_COLUMNS: { key: keyof AdminAssetOwnerItem; label: string }[] = [
  { key: 'bots_private', label: '私有Bot' },
  { key: 'bots_team', label: '团队Bot' },
  { key: 'bots_public', label: '公开Bot' },
  { key: 'mcp_servers', label: 'MCP' },
  { key: 'a2a_servers', label: 'A2A' },
  { key: 'skills_personal', label: '技能' },
  { key: 'inbound_clients', label: '入站凭证' },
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
      setError(e instanceof Error ? e.message : '加载资产总览失败')
    } finally {
      if (seq === seqRef.current) setLoading(false)
    }
  }, [searchQuery, roleFilter])

  // 搜索输入防抖(300ms), 与用户管理保持一致
  useEffect(() => {
    const timer = setTimeout(() => setSearchQuery(searchInput.trim()), 300)
    return () => clearTimeout(timer)
  }, [searchInput])

  // 筛选条件变化回到第1页重新加载
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 筛选变化时重置页码并拉取
    setPage(1)
    void load(1)
  }, [load])

  const summary = data?.summary
  const pagination = data?.pagination
  const roleLabel = useMemo(
    () => ROLE_FILTERS.find((r) => r.value === roleFilter)?.label ?? '全部角色',
    [roleFilter],
  )

  const handlePageChange = (target: number) => {
    if (loading) return
    const totalPages = pagination?.total_pages ?? 1
    if (target < 1 || target > totalPages) return
    setPage(target)
    void load(target)
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-medium">资产总览</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            按资产类型与属主两个维度汇总；仅展示计数，不展示资产地址或凭证。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="搜索用户名/显示名/手机号"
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
                  {option.label}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
          <Button
            variant="outline"
            size="sm"
            disabled={loading}
            onClick={() => void load(page)}
          >
            <RefreshCw className={`mr-1 h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            刷新
          </Button>
        </div>
      </div>

      {/* 类型维度汇总 */}
      {summary && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          {SUMMARY_CARDS.map((card) => (
            <div key={card.key} className="rounded-lg border bg-card p-3">
              <div className="text-xs text-muted-foreground">{card.label}</div>
              <div className="mt-1 text-2xl font-semibold tabular-nums">
                {summary[card.key]}
              </div>
              {card.hint && <div className="text-[11px] text-muted-foreground">{card.hint}</div>}
            </div>
          ))}
        </div>
      )}

      {loading && !data ? (
        <p className="py-12 text-center text-sm text-muted-foreground">加载中...</p>
      ) : error ? (
        <div className="flex flex-col items-center gap-2 py-12 text-sm text-destructive">
          <p>{error}</p>
          <Button variant="outline" size="sm" onClick={() => void load(page)}>重试</Button>
        </div>
      ) : data ? (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[900px] text-sm">
            <thead className="bg-muted/50 text-xs text-muted-foreground">
              <tr>
                <th className="px-3 py-2 text-left font-medium">用户</th>
                <th className="px-3 py-2 text-left font-medium">角色</th>
                {OWNER_COLUMNS.map((column) => (
                  <th key={column.key} className="px-3 py-2 text-right font-medium">
                    {column.label}
                  </th>
                ))}
                <th className="px-3 py-2 text-right font-medium">合计</th>
              </tr>
            </thead>
            <tbody>
              {data.items.length === 0 ? (
                <tr>
                  <td colSpan={OWNER_COLUMNS.length + 3} className="px-3 py-10 text-center text-muted-foreground">
                    没有匹配的用户
                  </td>
                </tr>
              ) : (
                data.items.map((item) => (
                  <tr key={item.user_id} className="border-t">
                    <td className="px-3 py-2">
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{item.display_name || item.username}</span>
                        {!item.is_active && <Badge variant="secondary">已禁用</Badge>}
                      </div>
                      <div className="text-xs text-muted-foreground">{item.username}</div>
                    </td>
                    <td className="px-3 py-2 text-xs text-muted-foreground">
                      {ROLE_LABELS[item.role] ?? item.role}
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
            共 {pagination.total} 个用户，第 {pagination.page} / {Math.max(pagination.total_pages, 1)} 页
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={loading || page <= 1}
              onClick={() => handlePageChange(page - 1)}
            >
              上一页
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={loading || page >= (pagination.total_pages ?? 1)}
              onClick={() => handlePageChange(page + 1)}
            >
              下一页
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}
