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

import { useEffect, useState, type CSSProperties } from 'react'
import { toast } from 'sonner'
import { Search } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { useI18n } from '@/i18n/provider'
import { adminApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'
import type { AdminUser } from '@/lib/api/types'

type Props = {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** 被转移资产的展示文案(如 Bot「分析助手」) */
  assetLabel: string
  /** 执行转移,成功后由调用方自行刷新列表 */
  onTransfer: (toUserId: string) => Promise<void>
}

/**
 * 资产所有权转移弹窗(仅超级管理员入口)
 *
 * 通过用户搜索选定接收人后确认转移; 仅修改属主, 配置/版本/凭证保持不变。
 * 接收人不能是当前属主(由后端校验并返回可读原因)。
 */
export function TransferOwnershipDialog({ open, onOpenChange, assetLabel, onTransfer }: Props) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [keyword, setKeyword] = useState('')
  const [users, setUsers] = useState<AdminUser[]>([])
  const [loading, setLoading] = useState(false)
  const [target, setTarget] = useState<AdminUser | null>(null)
  const [submitting, setSubmitting] = useState(false)

  // 每次打开重置选择, 避免沿用上一次的接收人
  useEffect(() => {
    if (open) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 弹窗打开时重置上一次的选择
      setKeyword('')
      setUsers([])
      setTarget(null)
    }
  }, [open])

  useEffect(() => {
    if (!open) return
    const timer = window.setTimeout(() => {
      void (async () => {
        try {
          setLoading(true)
          const data = await adminApi.listUsers({
            page: 1,
            page_size: 10,
            search: keyword.trim() || undefined,
          })
          setUsers(data.users || [])
        } catch (e) {
          toast.error(e instanceof Error ? e.message : t('admin.users.transfer.loadFailed'))
        } finally {
          setLoading(false)
        }
      })()
    }, 300)
    return () => window.clearTimeout(timer)
  }, [open, keyword, t])

  const handleConfirm = async () => {
    if (!target) {
      toast.error(t('admin.users.transfer.selectTargetFirst'))
      return
    }
    setSubmitting(true)
    try {
      await onTransfer(target.user_id)
      toast.success(t('admin.users.transfer.success', { name: target.display_name || target.username }))
      onOpenChange(false)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.users.transfer.failed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !submitting && onOpenChange(next)}>
      <DialogContent className="sm:max-w-[480px]">
        <DialogHeader>
          <DialogTitle>{t('admin.users.transfer.title')}</DialogTitle>
          <DialogDescription className="text-sm text-muted-foreground">
            {t('admin.users.transfer.description', { asset: assetLabel })}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="pl-8"
              placeholder={t('admin.users.transfer.searchPlaceholder')}
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>

          <div className={cn('max-h-56 overflow-y-auto rounded-md border', motionEnabled && 'motion-fade-up')}>
            {loading ? (
              <p className="py-6 text-center text-xs text-muted-foreground">{t('common.loading')}</p>
            ) : users.length === 0 ? (
              <p className={cn('py-6 text-center text-xs text-muted-foreground', motionEnabled && 'motion-fade-up')}>
                {t('admin.users.transfer.noMatch')}
              </p>
            ) : (
              <ul className="divide-y">
                {users.map((user, index) => {
                  const active = target?.user_id === user.user_id
                  return (
                    <li
                      key={user.user_id}
                      className={cn(motionEnabled && 'motion-list-item')}
                      style={
                        motionEnabled
                          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                          : undefined
                      }
                    >
                      <button
                        type="button"
                        onClick={() => setTarget(user)}
                        className={`flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm transition-colors cursor-pointer ${
                          active ? 'bg-primary/10 text-primary' : 'hover:bg-muted'
                        }`}
                      >
                        <span className="min-w-0">
                          <span className="block truncate font-medium">
                            {user.display_name || user.username}
                          </span>
                          <span className="block truncate text-xs text-muted-foreground">
                            {user.username}{user.phone ? ` · ${user.phone}` : ''}
                          </span>
                        </span>
                        {!user.is_active && (
                          <span className="shrink-0 text-xs text-destructive">
                            {t('admin.users.transfer.disabled')}
                          </span>
                        )}
                      </button>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={submitting}>
            {t('common.cancel')}
          </Button>
          <Button onClick={() => void handleConfirm()} disabled={submitting || !target}>
            {submitting ? t('admin.users.transfer.submitting') : t('admin.users.transfer.confirm')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
