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
import { Loader2, Search, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useI18n } from '@/i18n/provider'
import { adminApi } from '@/lib/api'
import type { AdminUser } from '@/lib/api/types'
import { deferTask } from '@/lib/ui/defer'
import { cn } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'
import { platformIdentityName, platformRoleName } from './role-label'

/** 每页条数（与用户管理列表同一分页接口） */
const PAGE_SIZE = 20
/** 距底部多少像素触发下一页 */
const LOAD_MORE_THRESHOLD = 24

type UserPickerProps = Readonly<{
  id?: string
  value: AdminUser | null
  onChange: (user: AdminUser | null) => void
  disabled?: boolean
  placeholder?: string
  /** 组织 ID：提供时只搜索可加入该组织的普通用户 */
  orgId?: string
  /**
   * 组织候选搜索模式
   *
   * - `fuzzy`：关键词模糊搜索（平台管理员与超管编辑组织成员）
   * - `exact`：完整用户名或手机号精确搜索（普通用户身份的组织 owner/admin 管理组织）
   */
  searchMode?: 'fuzzy' | 'exact'
  /** 平台角色过滤（如 `user`）：属主等场景仅允许普通用户候选 */
  role?: string
  /** 下拉框对齐方式（默认左对齐） */
  className?: string
}>

/**
 * 用户选择器
 *
 * 平台模式复用用户管理的分页查询接口（`adminApi.listUsers`，服务端分页 + 搜索）：
 * - 输入关键词 300ms 防抖后按页拉取；
 * - 列表滚动到底部自动加载下一页，直到最后一页；
 * - 选择后以「用户名 · 显示名」回填，只对外提供用户 ID。
 *
 * 组织模式复用 `adminApi.searchOrganizationCandidates`：
 * - `searchMode="fuzzy"`（默认）：聚焦/输入后 300ms 防抖按关键词模糊搜索，滚动分页；
 * - `searchMode="exact"`：聚焦与输入不自动请求、不弹出下拉框，输入完整用户名或手机号并点击
 *   「搜索」（或按 Enter）后精确查询，仅在搜索后展开下拉框；
 * - 选择后回填用户并关闭下拉框。
 */
export function UserPicker({
  id,
  value,
  onChange,
  disabled = false,
  placeholder,
  orgId,
  searchMode = 'fuzzy',
  role,
  className,
}: UserPickerProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const isExactSearchMode = Boolean(orgId) && searchMode === 'exact'
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [keyword, setKeyword] = useState('')
  const [searchedExact, setSearchedExact] = useState('')
  const [users, setUsers] = useState<AdminUser[]>([])
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(1)
  const [loading, setLoading] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [failed, setFailed] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const listRef = useRef<HTMLDivElement>(null)
  /** 请求序号：关键词切换时丢弃过期响应 */
  const seqRef = useRef(0)

  useEffect(() => {
    if (isExactSearchMode) return
    const timer = setTimeout(() => setKeyword(query.trim()), 300)
    return () => clearTimeout(timer)
  }, [query, isExactSearchMode])

  const fetchPage = useCallback(async (targetPage: number, replace: boolean, exactValue?: string) => {
    const seq = ++seqRef.current
    if (replace) {
      setLoading(true)
      setFailed(false)
    } else {
      setLoadingMore(true)
    }
    try {
      if (orgId) {
        const data = await adminApi.searchOrganizationCandidates(
          orgId,
          isExactSearchMode
            ? { page: targetPage, page_size: PAGE_SIZE, exact: exactValue ?? searchedExact }
            : { page: targetPage, page_size: PAGE_SIZE, search: keyword || undefined },
        )
        if (seq !== seqRef.current) return
        const list = (data.users ?? []).map((user): AdminUser => ({
          user_id: user.user_id,
          username: user.username,
          phone: '',
          role: 'user',
          is_active: true,
          display_name: user.display_name,
          email: user.email,
        }))

        setUsers((current) => (replace ? list : [...current, ...list]))
        setPage(targetPage)
        setTotalPages(data.pagination?.total_pages ?? 1)
      } else {
        const data = await adminApi.listUsers({
          page: targetPage,
          page_size: PAGE_SIZE,
          role: role || undefined,
          search: keyword || undefined,
        })
        if (seq !== seqRef.current) return
        const list = data.users ?? []
        setUsers((current) => (replace ? list : [...current, ...list]))
        setPage(targetPage)
        setTotalPages(data.pagination?.total_pages ?? 1)
      }
    } catch {
      if (seq !== seqRef.current) return
      setFailed(true)
      if (replace) setUsers([])
    } finally {
      if (seq === seqRef.current) {
        setLoading(false)
        setLoadingMore(false)
      }
    }
  }, [isExactSearchMode, keyword, orgId, role, searchedExact])

  // 平台模式与组织模糊模式：打开或关键词变化时回到第一页
  useEffect(() => {
    if (isExactSearchMode || !open) return
    deferTask(() => fetchPage(1, true))
  }, [open, isExactSearchMode, fetchPage])

  const loadMore = useCallback(() => {
    if (loading || loadingMore || page >= totalPages) return
    void fetchPage(page + 1, false, isExactSearchMode ? searchedExact : undefined)
  }, [loading, loadingMore, page, totalPages, fetchPage, isExactSearchMode, searchedExact])

  const handleScroll = () => {
    const el = listRef.current
    if (!el) return
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - LOAD_MORE_THRESHOLD) {
      loadMore()
    }
  }

  useEffect(() => {
    if (!open) return
    const handler = (event: MouseEvent) => {
      if (rootRef.current?.contains(event.target as Node)) return
      setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [open])

  const handleInputChange = (next: string) => {
    setQuery(next)
    if (isExactSearchMode) {
      seqRef.current += 1
      setSearchedExact('')
      setOpen(false)
      setUsers([])
      setFailed(false)
      setLoading(false)
      setLoadingMore(false)
      return
    }
    setOpen(true)
  }

  const searchExact = () => {
    const value = query.trim()
    if (!value || disabled || !orgId || !isExactSearchMode) return
    setSearchedExact(value)
    setOpen(true)
    void fetchPage(1, true, value)
  }

  const clearSelection = () => {
    onChange(null)
    setQuery('')
    setSearchedExact('')
    setOpen(false)
    setUsers([])
    setFailed(false)
    setLoading(false)
  }

  const selectUser = (user: AdminUser) => {
    onChange(user)
    setQuery('')
    setOpen(false)
    if (isExactSearchMode) {
      seqRef.current += 1
      setSearchedExact('')
      setUsers([])
      setFailed(false)
      setLoading(false)
    }
  }

  /** 用户显示名：用户名 · 显示名 */
  const userLabel = (user: AdminUser) => (
    user.display_name ? `${user.username} · ${user.display_name}` : user.username
  )

  /** 平台身份显示名：优先角色表名称 */
  const roleLabel = (user: AdminUser) => (
    user.role_name
      ? platformRoleName(t, user.role, user.role_name)
      : platformIdentityName(t, user.role)
  )

  return (
    <div ref={rootRef} className={cn('relative', className)}>
      {value ? (
        <div className="flex items-center gap-2 rounded-md border px-3 py-2">
          <span className="min-w-0 flex-1 truncate text-sm">{userLabel(value)}</span>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-7 px-2"
            disabled={disabled}
            onClick={clearSelection}
          >
            <X className="h-4 w-4" />
            <span className="sr-only">{t('admin.identity.userPicker.clear')}</span>
          </Button>
        </div>
      ) : (
        <>
          <div className="flex items-center gap-2">
            <div className="relative min-w-0 flex-1">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                id={id}
                className="pl-8"
                autoComplete="off"
                value={query}
                disabled={disabled}
                placeholder={placeholder ?? t(isExactSearchMode
                  ? 'admin.identity.userPicker.exactPlaceholder'
                  : 'admin.identity.userPicker.searchPlaceholder')}
                onChange={(event) => handleInputChange(event.target.value)}
                onFocus={() => {
                  if (!isExactSearchMode) setOpen(true)
                }}
                onKeyDown={(event) => {
                  if (isExactSearchMode && event.key === 'Enter') {
                    event.preventDefault()
                    searchExact()
                  }
                }}
              />
            </div>
            {isExactSearchMode && (
              <Button
                type="button"
                variant="outline"
                className="shrink-0"
                disabled={disabled || loading || !query.trim()}
                onClick={searchExact}
              >
                {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
                {t('admin.identity.userPicker.search')}
              </Button>
            )}
          </div>
          {open && (
            <div className="absolute z-30 mt-1 w-full overflow-hidden rounded-md border bg-popover shadow-lg">
              <div ref={listRef} className={cn('max-h-64 overflow-y-auto', motionEnabled && 'motion-fade-up')} onScroll={handleScroll}>
                {loading ? (
                  <div className="flex items-center gap-2 px-3 py-2 text-xs text-muted-foreground">
                    <Loader2 className="h-3 w-3 animate-spin" aria-hidden />
                    {t('admin.identity.loading')}
                  </div>
                ) : failed ? (
                  <p className="px-3 py-2 text-xs text-destructive">
                    {t('admin.identity.userPicker.loadFailed')}
                  </p>
                ) : users.length === 0 ? (
                  <p className={cn('px-3 py-2 text-xs text-muted-foreground', motionEnabled && 'motion-fade-up')}>
                    {t('admin.identity.userPicker.empty')}
                  </p>
                ) : (
                  <>
                    {users.map((user, index) => (
                      <button
                        key={user.user_id}
                        type="button"
                        className={cn(
                          'flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-accent',
                          motionEnabled && 'motion-list-item',
                        )}
                        style={
                          motionEnabled
                            ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                            : undefined
                        }
                        onClick={() => selectUser(user)}
                      >
                        <span className="min-w-0 truncate">{userLabel(user)}</span>
                        <span className="shrink-0 text-xs text-muted-foreground">{roleLabel(user)}</span>
                      </button>
                    ))}
                    {page < totalPages && (
                      <button
                        type="button"
                        className="flex w-full items-center justify-center gap-2 border-t px-3 py-2 text-xs text-muted-foreground hover:bg-accent"
                        onClick={loadMore}
                        disabled={loadingMore}
                      >
                        {loadingMore && <Loader2 className="h-3 w-3 animate-spin" aria-hidden />}
                        {t('admin.identity.userPicker.loadMore')}
                      </button>
                    )}
                  </>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
