'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { Loader2, Search, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useI18n } from '@/i18n/provider'
import { adminApi } from '@/lib/api'
import type { AdminUser } from '@/lib/api/types'
import { deferTask } from '@/lib/ui/defer'
import { cn } from '@/lib/utils'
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
  /** 平台角色过滤（如 `user`）：属主等场景仅允许普通用户候选 */
  role?: string
  /** 下拉框对齐方式（默认左对齐） */
  className?: string
}>

/**
 * 用户选择器
 *
 * 复用用户管理的分页查询接口（`adminApi.listUsers`，服务端分页 + 搜索）：
 * - 输入关键词 300ms 防抖后按页拉取；
 * - 列表滚动到底部自动加载下一页，直到最后一页；
 * - 选择后以「用户名 · 显示名」回填，只对外提供用户 ID。
 */
export function UserPicker({
  id,
  value,
  onChange,
  disabled = false,
  placeholder,
  orgId,
  role,
  className,
}: UserPickerProps) {
  const { t } = useI18n()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [keyword, setKeyword] = useState('')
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
    const timer = setTimeout(() => setKeyword(query.trim()), 300)
    return () => clearTimeout(timer)
  }, [query])

  const fetchPage = useCallback(async (targetPage: number, replace: boolean) => {
    const seq = ++seqRef.current
    if (replace) {
      setLoading(true)
      setFailed(false)
    } else {
      setLoadingMore(true)
    }
    try {
      if (orgId) {
        const data = await adminApi.searchOrganizationCandidates(orgId, {
          page: targetPage,
          page_size: PAGE_SIZE,
          search: keyword || undefined,
        })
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
  }, [keyword, orgId, role])

  // 打开或关键词变化时回到第一页
  useEffect(() => {
    if (!open) return
    deferTask(() => fetchPage(1, true))
  }, [open, fetchPage])

  const loadMore = useCallback(() => {
    if (loading || loadingMore || page >= totalPages) return
    void fetchPage(page + 1, false)
  }, [loading, loadingMore, page, totalPages, fetchPage])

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

  const selectUser = (user: AdminUser) => {
    onChange(user)
    setQuery('')
    setOpen(false)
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
            onClick={() => onChange(null)}
          >
            <X className="h-4 w-4" />
            <span className="sr-only">{t('admin.identity.userPicker.clear')}</span>
          </Button>
        </div>
      ) : (
        <>
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            id={id}
            className="pl-8"
            autoComplete="off"
            value={query}
            disabled={disabled}
            placeholder={placeholder ?? t('admin.identity.userPicker.searchPlaceholder')}
            onChange={(event) => {
              setQuery(event.target.value)
              setOpen(true)
            }}
            onFocus={() => setOpen(true)}
          />
          {open && (
            <div className="absolute z-30 mt-1 w-full overflow-hidden rounded-md border bg-popover shadow-lg">
              <div ref={listRef} className="max-h-64 overflow-y-auto" onScroll={handleScroll}>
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
                  <p className="px-3 py-2 text-xs text-muted-foreground">
                    {t('admin.identity.userPicker.empty')}
                  </p>
                ) : (
                  <>
                    {users.map((user) => (
                      <button
                        key={user.user_id}
                        type="button"
                        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-accent"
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
