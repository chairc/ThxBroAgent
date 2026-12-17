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

/**
 * 第三方登录平台配置(超管)
 *
 * 内嵌于「通用配置 → 登录页配置 → 其他登录方式」卡片:
 * 平台端点由后端固定适配器提供, 本组件只维护启用状态、ClientID/Secret、排序与展示信息。
 * ClientSecret 只写不读: 列表仅展示是否已配置, 编辑时留空表示保持原值。
 * 环境级开关 THIRD_PARTY_LOGIN_ENABLED 是最终否决门, 本页配置不能覆盖。
 */
import { useCallback, useEffect, useState, type CSSProperties } from 'react'
import { Loader2, Pencil, PlugZap, Plus, Trash2 } from 'lucide-react'
import { toast } from 'sonner'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { Switch } from '@/components/ui/switch'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import { adminApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'
import type { AdminIdentityProvider } from '@/lib/api'

type ProviderForm = {
  code: string
  display_name: string
  client_id: string
  client_secret: string
  sort_order: string
  icon_url: string
  enabled: boolean
}

const EMPTY_FORM: ProviderForm = {
  code: '',
  display_name: '',
  client_id: '',
  client_secret: '',
  sort_order: '0',
  icon_url: '',
  enabled: false,
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback
}

export function ThirdPartyLoginManagement() {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [providers, setProviders] = useState<AdminIdentityProvider[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [editing, setEditing] = useState<AdminIdentityProvider | null>(null)
  const [form, setForm] = useState<ProviderForm>(EMPTY_FORM)
  const [saving, setSaving] = useState(false)
  const [testingId, setTestingId] = useState<string | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<AdminIdentityProvider | null>(null)
  const [deleting, setDeleting] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const data = await adminApi.listIdentityProviders()
      setProviders(data.providers ?? [])
    } catch (err) {
      setLoadError(errorMessage(err, t('admin.thirdParty.loadFailed')))
    } finally {
      setLoading(false)
    }
  }, [t])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 挂载时拉取平台配置
    void load()
  }, [load])

  const { refreshing, refresh } = useRefresh(load)

  const openCreate = () => {
    setEditing(null)
    setForm(EMPTY_FORM)
    setDialogOpen(true)
  }

  const openEdit = (provider: AdminIdentityProvider) => {
    setEditing(provider)
    setForm({
      code: provider.code,
      display_name: provider.display_name,
      client_id: provider.client_id,
      client_secret: '',
      sort_order: String(provider.sort_order),
      icon_url: provider.icon_url ?? '',
      enabled: provider.enabled,
    })
    setDialogOpen(true)
  }

  const updateField = <K extends keyof ProviderForm>(key: K, value: ProviderForm[K]) => {
    setForm((prev) => ({ ...prev, [key]: value }))
  }

  const handleSave = async () => {
    if (!form.display_name.trim() || !form.client_id.trim()) {
      toast.error(t('admin.thirdParty.required'))
      return
    }
    if (!editing && (!form.code.trim() || !form.client_secret.trim())) {
      toast.error(t('admin.thirdParty.required'))
      return
    }
    setSaving(true)
    try {
      const base = {
        display_name: form.display_name.trim(),
        enabled: form.enabled,
        sort_order: Number(form.sort_order) || 0,
        icon_url: form.icon_url.trim() || null,
        client_id: form.client_id.trim(),
      }
      if (editing) {
        await adminApi.updateIdentityProvider(editing.id, {
          ...base,
          client_secret: form.client_secret.trim() || undefined,
        })
      } else {
        await adminApi.createIdentityProvider({
          ...base,
          code: form.code.trim().toLowerCase(),
          client_secret: form.client_secret.trim(),
        })
      }
      toast.success(t('admin.thirdParty.saveSuccess'))
      setDialogOpen(false)
      await load()
    } catch (err) {
      toast.error(errorMessage(err, t('admin.thirdParty.saveFailed')))
    } finally {
      setSaving(false)
    }
  }

  const toggleEnabled = async (provider: AdminIdentityProvider, enabled: boolean) => {
    try {
      await adminApi.updateIdentityProvider(provider.id, {
        display_name: provider.display_name,
        enabled,
        sort_order: provider.sort_order,
        icon_url: provider.icon_url ?? null,
        client_id: provider.client_id,
      })
      setProviders((prev) =>
        prev.map((item) => (item.id === provider.id ? { ...item, enabled } : item))
      )
    } catch (err) {
      toast.error(errorMessage(err, t('admin.thirdParty.saveFailed')))
    }
  }

  const handleTest = async (provider: AdminIdentityProvider) => {
    setTestingId(provider.id)
    try {
      const result = await adminApi.testIdentityProvider(provider.id)
      if (result.reachable) {
        toast.success(
          t('admin.thirdParty.testSuccess', { latency: String(result.latency_ms ?? 0) })
        )
      } else {
        toast.error(t('admin.thirdParty.testFailed', { message: result.message }))
      }
    } catch (err) {
      toast.error(errorMessage(err, t('admin.thirdParty.testFailed', { message: '-' })))
    } finally {
      setTestingId(null)
    }
  }

  const handleDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await adminApi.deleteIdentityProvider(deleteTarget.id)
      toast.success(t('admin.thirdParty.deleteSuccess'))
      setDeleteTarget(null)
      await load()
    } catch (err) {
      toast.error(errorMessage(err, t('admin.thirdParty.deleteFailed')))
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-0.5">
          <p className="text-sm font-medium">{t('admin.thirdParty.title')}</p>
          <p className="max-w-2xl text-xs text-muted-foreground">
            {t('admin.thirdParty.description')}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="cursor-pointer"
            onClick={() => void refresh()}
            disabled={loading || refreshing}
          >
            <RefreshIcon spinning={refreshing} className="size-4" />
            {t('admin.thirdParty.refresh')}
          </Button>
          <Button type="button" size="sm" className="cursor-pointer" onClick={openCreate}>
            <Plus className="size-4" aria-hidden />
            {t('admin.thirdParty.add')}
          </Button>
        </div>
      </div>

      <p className="rounded-md border border-warning-500/40 bg-warning-500/10 px-3 py-2 text-xs text-warning-700 dark:text-warning-400">
        {t('admin.thirdParty.envGateHint')}
      </p>

      <RefreshableContent refreshing={refreshing && providers.length > 0}>
      {loading && providers.length === 0 ? (
        <div className="flex items-center gap-2 py-6 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" aria-hidden />
          {t('admin.thirdParty.loading')}
        </div>
      ) : loadError ? (
        <div className="flex flex-col items-start gap-2 py-6 text-sm text-destructive">
          <p>{loadError}</p>
          <Button type="button" size="sm" variant="outline" onClick={() => void load()}>
            {t('admin.thirdParty.retry')}
          </Button>
        </div>
      ) : providers.length === 0 ? (
        <p className={cn('py-6 text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('admin.thirdParty.empty')}</p>
      ) : (
        <ul className={cn('flex flex-col gap-2', motionEnabled && 'motion-fade-up')}>
          {providers.map((provider, index) => (
            <li
              key={provider.id}
              className={cn('rounded-lg border p-3', motionEnabled && 'motion-list-item')}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                  : undefined
              }
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-medium">{provider.display_name}</span>
                    <Badge variant="outline">{provider.code}</Badge>
                    <Badge variant={provider.has_secret ? 'secondary' : 'destructive'}>
                      {provider.has_secret
                        ? t('admin.thirdParty.secretConfigured')
                        : t('admin.thirdParty.secretMissing')}
                    </Badge>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {t('admin.thirdParty.clientId')}: {provider.client_id}
                    {' · '}
                    {t('admin.thirdParty.sortOrder')}: {provider.sort_order}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="flex items-center gap-2">
                    <Switch
                      checked={provider.enabled}
                      onCheckedChange={(checked) => void toggleEnabled(provider, checked)}
                      aria-label={t('admin.thirdParty.enabled')}
                    />
                    <span className="text-xs text-muted-foreground">
                      {provider.enabled
                        ? t('admin.thirdParty.enabledOn')
                        : t('admin.thirdParty.enabledOff')}
                    </span>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="cursor-pointer"
                    disabled={testingId === provider.id}
                    onClick={() => void handleTest(provider)}
                  >
                    {testingId === provider.id ? (
                      <Loader2 className="size-4 animate-spin" aria-hidden />
                    ) : (
                      <PlugZap className="size-4" aria-hidden />
                    )}
                    {t('admin.thirdParty.test')}
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="cursor-pointer"
                    onClick={() => openEdit(provider)}
                  >
                    <Pencil className="size-4" aria-hidden />
                    {t('admin.thirdParty.edit')}
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="destructive"
                    className="cursor-pointer"
                    onClick={() => setDeleteTarget(provider)}
                  >
                    <Trash2 className="size-4" aria-hidden />
                    {t('admin.thirdParty.delete')}
                  </Button>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
      </RefreshableContent>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {editing ? t('admin.thirdParty.editTitle') : t('admin.thirdParty.createTitle')}
            </DialogTitle>
            <DialogDescription>{t('admin.thirdParty.dialogDescription')}</DialogDescription>
          </DialogHeader>
          <div className="grid gap-3">
            <div className="grid gap-1.5">
              <Label htmlFor="tp-code">{t('admin.thirdParty.code')}</Label>
              <Input
                id="tp-code"
                value={form.code}
                disabled={editing !== null}
                placeholder="github / wechat"
                onChange={(e) => updateField('code', e.target.value)}
              />
              <p className="text-xs text-muted-foreground">{t('admin.thirdParty.codeHint')}</p>
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="tp-name">{t('admin.thirdParty.displayName')}</Label>
              <Input
                id="tp-name"
                value={form.display_name}
                onChange={(e) => updateField('display_name', e.target.value)}
              />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="tp-client-id">{t('admin.thirdParty.clientId')}</Label>
              <Input
                id="tp-client-id"
                value={form.client_id}
                onChange={(e) => updateField('client_id', e.target.value)}
              />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="tp-secret">{t('admin.thirdParty.clientSecret')}</Label>
              <Input
                id="tp-secret"
                type="password"
                autoComplete="new-password"
                value={form.client_secret}
                placeholder={editing ? t('admin.thirdParty.clientSecretKeep') : ''}
                onChange={(e) => updateField('client_secret', e.target.value)}
              />
              <p className="text-xs text-muted-foreground">
                {t('admin.thirdParty.clientSecretHint')}
              </p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="grid gap-1.5">
                <Label htmlFor="tp-sort">{t('admin.thirdParty.sortOrder')}</Label>
                <Input
                  id="tp-sort"
                  type="number"
                  min={0}
                  value={form.sort_order}
                  onChange={(e) => updateField('sort_order', e.target.value)}
                />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor="tp-icon">{t('admin.thirdParty.iconUrl')}</Label>
                <Input
                  id="tp-icon"
                  value={form.icon_url}
                  placeholder="https://"
                  onChange={(e) => updateField('icon_url', e.target.value)}
                />
              </div>
            </div>
            <div className="flex items-center justify-between gap-3 rounded-md border px-3 py-2">
              <div className="space-y-0.5">
                <Label htmlFor="tp-enabled">{t('admin.thirdParty.enabled')}</Label>
                <p className="text-xs text-muted-foreground">
                  {t('admin.thirdParty.enabledHint')}
                </p>
              </div>
              <Switch
                id="tp-enabled"
                checked={form.enabled}
                onCheckedChange={(checked) => updateField('enabled', checked)}
              />
            </div>
          </div>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              className="cursor-pointer"
              onClick={() => setDialogOpen(false)}
              disabled={saving}
            >
              {t('admin.thirdParty.cancel')}
            </Button>
            <Button
              type="button"
              className="cursor-pointer"
              onClick={() => void handleSave()}
              disabled={saving}
            >
              {saving ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
              {saving ? t('admin.thirdParty.saving') : t('admin.thirdParty.save')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
        title={t('admin.thirdParty.deleteTitle')}
        description={t('admin.thirdParty.deleteDescription')}
        confirmText={t('admin.thirdParty.delete')}
        loading={deleting}
        onConfirm={() => void handleDelete()}
      />
    </div>
  )
}
