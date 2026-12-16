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

import { useCallback, useEffect, useState } from 'react'
import { Copy, Link2, Trash2, UserPlus } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { useI18n } from '@/i18n/provider'
import { driveApi } from '@/lib/api/drive'
import type { DriveEntry, DriveShareData, DriveShareLinkData } from '@/lib/api/types'

/**
 * 共享与外链管理弹窗
 */
export function DriveShareDialog({
  entry,
  open,
  onClose,
  shareLinkEnabled,
}: Readonly<{
  entry: DriveEntry | null
  open: boolean
  onClose: () => void
  shareLinkEnabled: boolean
}>) {
  const { t } = useI18n()
  const [shares, setShares] = useState<DriveShareData[]>([])
  const [links, setLinks] = useState<DriveShareLinkData[]>([])
  const [grantee, setGrantee] = useState('')
  const [permission, setPermission] = useState<'viewer' | 'editor'>('viewer')
  const [password, setPassword] = useState('')
  const [expiresAt, setExpiresAt] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    if (!entry) return
    try {
      const [shareData, linkData] = await Promise.all([
        driveApi.listShares(entry.entry_id),
        shareLinkEnabled
          ? driveApi.listShareLinks(entry.entry_id)
          : Promise.resolve({ links: [] }),
      ])
      setShares(shareData.shares)
      setLinks(linkData.links)
    } catch {
      setShares([])
      setLinks([])
    }
  }, [entry, shareLinkEnabled])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 打开弹窗时拉取共享与外链列表
    if (open) void load()
  }, [open, load])

  if (!entry) return null

  const addShare = async () => {
    if (!grantee.trim()) return
    setBusy(true)
    try {
      await driveApi.addShare(entry.entry_id, {
        grantee_user_id: grantee.trim(),
        permission,
      })
      setGrantee('')
      await load()
    } catch (error) {
      toast.error(
        t('library.toast.error', {
          detail: error instanceof Error ? error.message : String(error),
        })
      )
    } finally {
      setBusy(false)
    }
  }

  const createLink = async () => {
    setBusy(true)
    try {
      await driveApi.createShareLink(entry.entry_id, {
        password: password || undefined,
        expires_at: expiresAt ? new Date(expiresAt).toISOString() : undefined,
      })
      setPassword('')
      setExpiresAt('')
      await load()
    } catch (error) {
      toast.error(
        t('library.toast.error', {
          detail: error instanceof Error ? error.message : String(error),
        })
      )
    } finally {
      setBusy(false)
    }
  }

  const copyLink = async (token: string) => {
    const url = `${window.location.origin}/drive/public/${token}`
    try {
      await navigator.clipboard.writeText(url)
      toast.success(t('library.common.copied'))
    } catch {
      toast.error(t('library.toast.error', { detail: url }))
    }
  }

  return (
    <Dialog open={open} onOpenChange={(value) => (!value ? onClose() : undefined)}>
      <DialogContent className="max-h-[80vh] max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t('library.share.title')}</DialogTitle>
        </DialogHeader>

        <section className="space-y-3">
          <p className="text-sm font-medium">{t('library.share.people')}</p>
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-40 flex-1 space-y-1.5">
              <Label htmlFor="drive-share-grantee">{t('library.share.userIdPlaceholder')}</Label>
              <Input
                id="drive-share-grantee"
                value={grantee}
                onChange={(event) => setGrantee(event.target.value)}
                placeholder={t('library.share.userIdPlaceholder')}
              />
            </div>
            <div className="w-32 space-y-1.5">
              <Label>{t('library.share.permission')}</Label>
              <Select
                value={permission}
                onValueChange={(value) => setPermission(value as 'viewer' | 'editor')}
              >
                <SelectTrigger className="w-full">
                  <SelectValue
                    placeholder={
                      permission === 'viewer'
                        ? t('library.share.viewer')
                        : t('library.share.editor')
                    }
                  />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="viewer" onClick={() => setPermission('viewer')}>
                    {t('library.share.viewer')}
                  </SelectItem>
                  <SelectItem value="editor" onClick={() => setPermission('editor')}>
                    {t('library.share.editor')}
                  </SelectItem>
                </SelectContent>
              </Select>
            </div>
            <Button size="sm" onClick={() => void addShare()} disabled={busy || !grantee.trim()}>
              <UserPlus className="size-4" />
              {t('library.share.add')}
            </Button>
          </div>

          <div className="space-y-1">
            {shares.length === 0 && (
              <p className="text-sm text-muted-foreground">{t('library.share.empty')}</p>
            )}
            {shares.map((share) => (
              <div
                key={share.share_id}
                className="flex items-center justify-between rounded-md border px-3 py-2 text-sm"
              >
                <div className="min-w-0">
                  <p className="truncate">{share.grantee_user_id}</p>
                  <p className="text-xs text-muted-foreground">
                    {share.permission === 'editor'
                      ? t('library.share.editor')
                      : t('library.share.viewer')}
                  </p>
                </div>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label={t('library.share.remove')}
                  onClick={() => {
                    void driveApi
                      .removeShare(entry.entry_id, share.grantee_user_id)
                      .then(load)
                      .catch(() => toast.error(t('library.common.error')))
                  }}
                >
                  <Trash2 className="size-4" />
                </Button>
              </div>
            ))}
          </div>
        </section>

        {shareLinkEnabled && (
          <section className="space-y-3 border-t pt-4">
            <p className="text-sm font-medium">{t('library.share.links')}</p>
            <div className="flex flex-wrap items-end gap-2">
              <div className="min-w-36 flex-1 space-y-1.5">
                <Label htmlFor="drive-share-password">{t('library.share.password')}</Label>
                <Input
                  id="drive-share-password"
                  type="password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder={t('library.share.password')}
                />
              </div>
              <div className="min-w-44 space-y-1.5">
                <Label htmlFor="drive-share-expires">{t('library.share.expires')}</Label>
                <Input
                  id="drive-share-expires"
                  type="datetime-local"
                  value={expiresAt}
                  onChange={(event) => setExpiresAt(event.target.value)}
                />
              </div>
              <Button size="sm" onClick={() => void createLink()} disabled={busy}>
                <Link2 className="size-4" />
                {t('library.share.createLink')}
              </Button>
            </div>

            <div className="space-y-1">
              {links.map((link) => (
                <div
                  key={link.link_id}
                  className="flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm"
                >
                  <div className="min-w-0">
                    <p className="truncate font-mono text-xs">{link.token}</p>
                    <p className="text-xs text-muted-foreground">
                      {link.has_password ? t('library.share.password') : t('library.common.unlimited')}
                      {link.expires_at ? ` · ${link.expires_at}` : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-1">
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={t('library.share.copyLink')}
                      onClick={() => void copyLink(link.token)}
                    >
                      <Copy className="size-4" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={t('library.share.revoke')}
                      onClick={() => {
                        void driveApi
                          .revokeShareLink(link.link_id)
                          .then(load)
                          .catch(() => toast.error(t('library.common.error')))
                      }}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}
      </DialogContent>
    </Dialog>
  )
}
