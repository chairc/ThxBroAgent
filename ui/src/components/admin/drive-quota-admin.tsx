'use client'

import { useCallback, useEffect, useState, type CSSProperties } from 'react'
import { RefreshCw, Save, Search } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { driveApi } from '@/lib/api/drive'
import { systemSettingsApi } from '@/lib/api/system-settings'
import type { AdminDriveUserQuota } from '@/lib/api/types'
import { cn, formatFileSize } from '@/lib/utils'

/** 默认配额覆盖键(0 表示不限) */
const DEFAULT_QUOTA_KEY = 'library_config.default_quota_bytes'

/**
 * 资料库配额管理
 *
 * 超管可设置全局默认配额、查看每个用户的已用空间、设置配额并重算用量。
 */
export function DriveQuotaAdmin() {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [users, setUsers] = useState<AdminDriveUserQuota[]>([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [draft, setDraft] = useState<Record<string, string>>({})
  const [busyId, setBusyId] = useState('')
  const [defaultQuota, setDefaultQuota] = useState('')
  const [savingDefault, setSavingDefault] = useState(false)

  const load = useCallback(async (keyword: string) => {
    setLoading(true)
    try {
      const data = await driveApi.listUserQuotas(keyword)
      setUsers(data.users)
      setDraft(
        Object.fromEntries(
          data.users.map((user) => [user.user_id, String(user.quota_bytes)])
        )
      )
    } catch {
      setUsers([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 进入视图时加载用户配额列表
    void load('')
  }, [load])

  useEffect(() => {
    let alive = true
    systemSettingsApi
      .getAdmin()
      .then((view) => {
        if (!alive) return
        const value = view.overrides[DEFAULT_QUOTA_KEY]
        setDefaultQuota(value === undefined || value === null ? '' : String(value))
      })
      .catch(() => {
        if (alive) setDefaultQuota('')
      })
    return () => {
      alive = false
    }
  }, [])

  /** 保存全局默认配额: 空值表示清除覆盖, 回退到 config.yaml */
  const saveDefaultQuota = async () => {
    const trimmed = defaultQuota.trim()
    const value = trimmed === '' ? null : Number(trimmed)
    if (value !== null && (!Number.isFinite(value) || value < 0)) return
    setSavingDefault(true)
    try {
      const view = await systemSettingsApi.update({ [DEFAULT_QUOTA_KEY]: value })
      const saved = view.overrides[DEFAULT_QUOTA_KEY]
      setDefaultQuota(saved === undefined || saved === null ? '' : String(saved))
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
    const value = Number(draft[user.user_id] ?? user.quota_bytes)
    if (!Number.isFinite(value) || value < 0) return
    setBusyId(user.user_id)
    try {
      await driveApi.setUserQuota(user.user_id, value)
      toast.success(t('library.toast.saved'))
      await load(query)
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
    setBusyId(user.user_id)
    try {
      await driveApi.recomputeUserUsage(user.user_id)
      toast.success(t('library.admin.recomputed'))
      await load(query)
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

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <div>
        <h2 className="text-lg font-semibold">{t('library.admin.title')}</h2>
        <p className="text-sm text-muted-foreground">{t('library.admin.description')}</p>
      </div>

      <section className="flex flex-wrap items-end gap-3 rounded-md border bg-muted/20 p-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="drive-default-quota">{t('library.admin.defaultQuota')}</Label>
          <Input
            id="drive-default-quota"
            type="number"
            min={0}
            value={defaultQuota}
            onChange={(event) => setDefaultQuota(event.target.value)}
            placeholder="0"
            className="h-8 w-48"
          />
        </div>
        <p className="min-w-56 flex-1 text-xs text-muted-foreground">
          {t('library.admin.defaultQuotaHint')}
        </p>
        <Button
          size="sm"
          variant="outline"
          disabled={savingDefault}
          onClick={() => void saveDefaultQuota()}
        >
          <Save className="size-3.5" />
          {t('library.admin.save')}
        </Button>
      </section>

      <div className="flex items-center gap-2">
        <div className="relative w-72">
          <Search className="pointer-events-none absolute left-2 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter') void load(query)
            }}
            placeholder={t('library.admin.searchPlaceholder')}
            className="pl-8"
          />
        </div>
        <Button variant="outline" size="sm" onClick={() => void load(query)}>
          {t('library.common.search')}
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-auto rounded-md border">
        <div className="grid grid-cols-[1.4fr_1fr_1fr_0.7fr_auto] gap-2 border-b bg-muted/40 px-3 py-2 text-xs font-medium text-muted-foreground">
          <span>{t('library.admin.user')}</span>
          <span>{t('library.admin.used')}</span>
          <span>{t('library.admin.quota')}</span>
          <span>{t('library.admin.files')}</span>
          <span />
        </div>
        {loading && (
          <p className="px-3 py-6 text-sm text-muted-foreground">{t('library.common.loading')}</p>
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
                'grid grid-cols-[1.4fr_1fr_1fr_0.7fr_auto] items-center gap-2 border-b px-3 py-2 text-sm last:border-b-0',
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
              <span className="text-muted-foreground">{user.file_count}</span>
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
            </div>
          ))}
      </div>
    </div>
  )
}
