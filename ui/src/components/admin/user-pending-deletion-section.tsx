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
 * 待注销账户区块（超管）
 *
 * 展示脱敏后的待注销账户列表，支持手动刷新与撤销注销请求；
 * 请求状态与数据由用户管理视图持有，本组件只负责区块渲染与回调透传。
 */
import type { CSSProperties } from 'react'
import { Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { useI18n } from '@/i18n/provider'
import type { AdminPendingDeletionUser } from '@/lib/api/types'
import { cn } from '@/lib/utils'

export type PendingDeletionsState = 'loading' | 'ready' | 'error'

type UserPendingDeletionSectionProps = Readonly<{
  pendingDeletions: AdminPendingDeletionUser[]
  state: PendingDeletionsState
  motionEnabled: boolean
  onRefresh: () => void
  onCancelRequest: (item: AdminPendingDeletionUser) => void
}>

export function UserPendingDeletionSection({
  pendingDeletions,
  state,
  motionEnabled,
  onRefresh,
  onCancelRequest,
}: UserPendingDeletionSectionProps) {
  const { t, locale } = useI18n()
  return (
    <section className="rounded-lg border" aria-labelledby="pending-deletion-heading">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b px-4 py-3">
        <div className="min-w-0">
          <h3 id="pending-deletion-heading" className="text-sm font-medium">
            {t('admin.users.pendingDeletion.title')}
          </h3>
          <p className="mt-1 text-xs text-muted-foreground">
            {t('admin.users.pendingDeletion.description')}
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          variant="outline"
          className="cursor-pointer"
          onClick={onRefresh}
          disabled={state === 'loading'}
        >
          <RefreshIcon
            spinning={state === 'loading'}
            className="h-4 w-4"
          />
          {t('admin.users.pendingDeletion.refresh')}
        </Button>
      </div>

      <RefreshableContent
        refreshing={state === 'loading' && pendingDeletions.length > 0}
      >
        {state === 'loading' && pendingDeletions.length === 0 ? (
          <div className="flex items-center gap-2 px-4 py-3 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
            {t('admin.users.pendingDeletion.loading')}
          </div>
        ) : state === 'error' ? (
          <p className="px-4 py-3 text-sm text-muted-foreground">
            {t('admin.users.pendingDeletion.loadFailed')}
          </p>
        ) : pendingDeletions.length === 0 ? (
          <p className={cn('px-4 py-3 text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
            {t('admin.users.pendingDeletion.empty')}
          </p>
        ) : (
          <ul className={cn('divide-y', motionEnabled && 'motion-fade-up')}>
            {pendingDeletions.map((item, index) => (
              <li
                key={item.user_id}
                className={cn(
                  'flex flex-wrap items-center justify-between gap-3 px-4 py-3',
                  motionEnabled && 'motion-list-item',
                )}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                    : undefined
                }
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">
                    {item.username_masked}
                    {item.display_name_masked ? ` · ${item.display_name_masked}` : ''}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {t('admin.users.pendingDeletion.requestedAt')}:{' '}
                    {item.deletion_requested_at
                      ? new Date(item.deletion_requested_at).toLocaleString(locale)
                      : '-'}
                    {' · '}
                    {t('admin.users.pendingDeletion.dueAt')}:{' '}
                    {item.deletion_due_at
                      ? new Date(item.deletion_due_at).toLocaleString(locale)
                      : '-'}
                    {' · '}
                    {t('admin.users.pendingDeletion.attempts', { count: item.cleanup_attempts })}
                  </p>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="cursor-pointer"
                  onClick={() => onCancelRequest(item)}
                >
                  {t('admin.users.pendingDeletion.cancel')}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </RefreshableContent>
    </section>
  )
}
