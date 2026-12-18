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

import { useCallback, useEffect, useState, type CSSProperties } from 'react'
import { RefreshCw, Save, Search } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { DataPagination } from '@/components/ui/data-pagination'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useI18n } from '@/i18n/provider'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { driveApi } from '@/lib/api/drive'
import type { AdminDriveUserQuota } from '@/lib/api/types'
import { cn, formatFileSize } from '@/lib/utils'

/**
 * 资料库配额管理
 *
 * 查看配额需 `admin.drive.read`，编辑配额与重算用量需 `admin.drive.write`；
 * 包含全局默认配额与单用户配额。
 */
export function DriveQuotaAdmin() {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const { can } = useAuth()
  const canRead = can('admin.drive.read')
  const canWrite = can('admin.drive.write')
  const [users, setUsers] = useState<AdminDriveUserQuota[]>([])
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [total, setTotal] = useState(0)
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [draft, setDraft] = useState<Record<string, string>>({})
  const [busyId, setBusyId] = useState('')
  const [defaultQuota, setDefaultQuota] = useState('')
  const [savingDefault, setSavingDefault] = useState(false)

  const load = useCallback(async (keyword: string, targetPage = 1, targetSize = 20) => {
    setLoading(true)
    try {
      const data = await driveApi.listUserQuotas(keyword, targetPage, targetSize)
      setUsers(data.users)
      setTotal(data.pagination?.total ?? data.users.length)
      setPage(targetPage)
      setDraft(
        Object.fromEntries(
          data.users.map((user) => [user.user_id, String(user.quota_bytes)])
        )
      )
    } catch {
      setUsers([])
      setTotal(0)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!canRead) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 无查看权限时结束加载态
      setLoading(false)
      return
    }
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 进入视图时加载用户配额列表
    void load('', 1, pageSize)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canRead, load])

  useEffect(() => {
    if (!canRead) return
    let alive = true
    driveApi
      .getDefaultQuota()
      .then((data) => {
        if (!alive) return
        setDefaultQuota(data.quota_bytes === null ? '' : String(data.quota_bytes))
      })
      .catch(() => {
        if (alive) setDefaultQuota('')
      })
    return () => {
      alive = false
    }
  }, [canRead])

  /** 保存全局默认配额: 空值表示清除覆盖, 回退到 config.yaml */
  const saveDefaultQuota = async () => {
    if (!canWrite) return
    const trimmed = defaultQuota.trim()
    const value = trimmed === '' ? null : Number(trimmed)
    if (value !== null && (!Number.isFinite(value) || value < 0)) return
    setSavingDefault(true)
    try {
      const saved = await driveApi.setDefaultQuota(value)
      setDefaultQuota(saved.quota_bytes === null ? '' : String(saved.quota_bytes))
      toast.success(t('library.admin.defaultQuotaSaved'))
    } catch (error) {
      toast.error(
        t('library.toast.error', {
          detail: error instanceof Error ? error.message : String(error),
        })
      )
    } finally {
      setSavingDefault(false)
    }
  }

  const saveQuota = async (user: AdminDriveUserQuota) => {
    if (!canWrite) return
    const value = Number(draft[user.user_id] ?? user.quota_bytes)
    if (!Number.isFinite(value) || value < 0) return
    setBusyId(user.user_id)
    try {
      await driveApi.setUserQuota(user.user_id, value)
      toast.success(t('library.toast.saved'))
      await load(query, page, pageSize)
    } catch (error) {
      toast.error(
        t('library.toast.error', {
          detail: error instanceof Error ? error.message : String(error),
        })
      )
    } finally {
      setBusyId('')
    }
  }

  const recompute = async (user: AdminDriveUserQuota) => {
    if (!canWrite) return
    setBusyId(user.user_id)
    try {
      await driveApi.recomputeUserUsage(user.user_id)
      toast.success(t('library.admin.recomputed'))
      await load(query, page, pageSize)
    } catch (error) {
      toast.error(
        t('library.toast.error', {
          detail: error instanceof Error ? error.message : String(error),
        })
      )
    } finally {
      setBusyId('')
    }
  }

  if (!canRead) {
    return (
      <div className="flex h-full min-h-0 flex-col gap-3">
        <div>
          <h2 className="text-lg font-semibold">{t('library.admin.title')}</h2>
          <p className="text-sm text-muted-foreground">{t('library.admin.description')}</p>
        </div>
        <p className="text-sm text-muted-foreground">{t('library.admin.noReadPermission')}</p>
      </div>
    )
  }

  const rowGridClass = canWrite
    ? 'grid-cols-[1.4fr_1fr_1fr_0.7fr_auto]'
    : 'grid-cols-[1.4fr_1fr_1fr_0.7fr]'

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <div>
        <h2 className="text-lg font-semibold">{t('library.admin.title')}</h2>
        <p className="text-sm text-muted-foreground">{t('library.admin.description')}</p>
        {!canWrite && (
          <p className="mt-1 text-xs text-muted-foreground">{t('library.admin.readonlyHint')}</p>
        )}
      </div>

      <section className="flex flex-wrap items-end gap-3 rounded-md border bg-muted/20 p-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="drive-default-quota">{t('library.admin.defaultQuota')}</Label>
          <Input
            id="drive-default-quota"
            type="number"
            min={0}
            value={defaultQuota}
            disabled={!canWrite}
            onChange={(event) => setDefaultQuota(event.target.value)}
            placeholder="0"
            className="h-8 w-48"
          />
        </div>
        <p className="min-w-56 flex-1 text-xs text-muted-foreground">
          {t('library.admin.defaultQuotaHint')}
        </p>
        {canWrite && (
          <Button
            size="sm"
            variant="outline"
            disabled={savingDefault}
            onClick={() => void saveDefaultQuota()}
          >
            <Save className="size-3.5" />
            {t('library.admin.save')}
          </Button>
        )}
      </section>

      <div className="flex items-center gap-2">
        <div className="relative w-72">
          <Search className="pointer-events-none absolute left-2 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter') void load(query, 1, pageSize)
            }}
            placeholder={t('library.admin.searchPlaceholder')}
            className="pl-8"
          />
        </div>
        <Button variant="outline" size="sm" onClick={() => void load(query, 1, pageSize)}>
          {t('library.common.search')}
        </Button>
      </div>

      <div className={cn('min-h-0 flex-1 overflow-auto rounded-md border', motionEnabled && 'motion-fade-up')}>
        <div
          className={cn(
            'grid gap-2 border-b bg-muted/40 px-3 py-2 text-xs font-medium text-muted-foreground',
            rowGridClass
          )}
        >
          <span>{t('library.admin.user')}</span>
          <span>{t('library.admin.used')}</span>
          <span>{t('library.admin.quota')}</span>
          <span>{t('library.admin.files')}</span>
          {canWrite && <span />}
        </div>
        {loading && (
          <p className={cn('px-3 py-6 text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('library.common.loading')}</p>
        )}
        {!loading && users.length === 0 && (
          <p
            className={cn(
              'px-3 py-6 text-sm text-muted-foreground',
              motionEnabled && 'motion-fade-up'
            )}
          >
            {t('library.admin.empty')}
          </p>
        )}
        {!loading &&
          users.map((user, index) => (
            <div
              key={user.user_id}
              className={cn(
                'grid items-center gap-2 border-b px-3 py-2 text-sm last:border-b-0',
                rowGridClass,
                motionEnabled && 'motion-list-item'
              )}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                  : undefined
              }
            >
              <div className="min-w-0">
                <p className="truncate font-medium">{user.username || user.user_id}</p>
                <p className="truncate text-xs text-muted-foreground">
                  {user.email || user.phone || user.user_id}
                </p>
              </div>
              <span className="text-muted-foreground">{formatFileSize(user.used_bytes)}</span>
              {canWrite ? (
                <Input
                  type="number"
                  min={0}
                  value={draft[user.user_id] ?? String(user.quota_bytes)}
                  onChange={(event) =>
                    setDraft((current) => ({ ...current, [user.user_id]: event.target.value }))
                  }
                  className="h-8"
                  aria-label={t('library.admin.quota')}
                />
              ) : (
                <span className="text-muted-foreground">{user.quota_bytes}</span>
              )}
              <span className="text-muted-foreground">{user.file_count}</span>
              {canWrite && (
                <div className="flex items-center gap-1">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busyId === user.user_id}
                    onClick={() => void saveQuota(user)}
                  >
                    <Save className="size-3.5" />
                    {t('library.admin.save')}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={busyId === user.user_id}
                    onClick={() => void recompute(user)}
                  >
                    <RefreshCw className="size-3.5" />
                    {t('library.admin.recompute')}
                  </Button>
                </div>
              )}
            </div>
          ))}
      </div>

      <DataPagination
        page={page}
        pageSize={pageSize}
        total={total}
        loading={loading}
        className="shrink-0"
        onPageChange={(nextPage) => void load(query, nextPage, pageSize)}
        onPageSizeChange={(nextSize) => {
          setPageSize(nextSize)
          void load(query, 1, nextSize)
        }}
      />
    </div>
  )
}
