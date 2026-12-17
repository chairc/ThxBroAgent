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
import { toast } from 'sonner'
import { Archive } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { adminApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type { AdminOrphanAssetGroup, AdminOrphanAssets } from '@/lib/api/types'

type GroupKey = keyof AdminOrphanAssets

const GROUPS: { key: GroupKey; labelKey: MessageKey; hintKey: MessageKey }[] = [
  {
    key: 'skills',
    labelKey: 'admin.release.orphan.group.skills.label',
    hintKey: 'admin.release.orphan.group.skills.hint',
  },
  {
    key: 'bots',
    labelKey: 'admin.release.orphan.group.bots.label',
    hintKey: 'admin.release.orphan.group.bots.hint',
  },
  {
    key: 'mcp_servers',
    labelKey: 'admin.release.orphan.group.mcp.label',
    hintKey: 'admin.release.orphan.group.mcp.hint',
  },
  {
    key: 'a2a_servers',
    labelKey: 'admin.release.orphan.group.a2a.label',
    hintKey: 'admin.release.orphan.group.a2a.hint',
  },
  {
    key: 'session_bot_bindings',
    labelKey: 'admin.release.orphan.group.bindings.label',
    hintKey: 'admin.release.orphan.group.bindings.hint',
  },
]

function GroupCard({
  label,
  hint,
  countLabel,
  group,
  index,
}: {
  label: string
  hint: string
  countLabel: string
  group: AdminOrphanAssetGroup
  index: number
}) {
  const { enabled: motionEnabled } = useMotion()
  return (
    <div
      className={cn('rounded-lg border bg-card p-4', motionEnabled && 'motion-list-item')}
      style={
        motionEnabled
          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
          : undefined
      }
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium">{label}</span>
        <Badge variant={group.total > 0 ? 'destructive' : 'secondary'}>{countLabel}</Badge>
      </div>
      <p className="mt-1 text-xs text-muted-foreground">{hint}</p>
      {group.sample.length > 0 && (
        <ul className={cn('mt-2 max-h-32 space-y-0.5 overflow-y-auto text-xs text-muted-foreground', motionEnabled && 'motion-fade-up')}>
          {group.sample.map((item, itemIndex) => (
            <li
              key={item}
              className={cn('truncate font-mono', motionEnabled && 'motion-list-item')}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(itemIndex, 7)) } as CSSProperties)
                  : undefined
              }
            >{item}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

/**
 * 管理端「孤儿资产报告」（仅超级管理员）
 *
 * 只读盘点属主已不存在的技能/Bot/MCP/A2A 与会话绑定；
 * 唯一批量处置入口是归档孤儿技能（软删，可恢复）。
 */
export function OrphanAssets() {
  const { t } = useI18n()
  const { can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const canRead = can('admin.asset.orphans.read')
  const canWrite = can('admin.asset.orphans.write')
  const [data, setData] = useState<AdminOrphanAssets | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [archiving, setArchiving] = useState(false)

  const load = useCallback(async () => {
    if (!canRead) {
      setLoading(false)
      return
    }
    setLoading(true)
    setError(null)
    try {
      setData(await adminApi.listOrphanAssets())
    } catch (e) {
      setError(e instanceof Error ? e.message : t('admin.release.orphan.toast.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [canRead, t])

  useEffect(() => {
    if (!canRead) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 进入页面时拉取孤儿资产报告
    void load()
  }, [canRead, load])

  const { refreshing, refresh } = useRefresh(load)

  const handleArchive = async () => {
    if (!canWrite) return
    setArchiving(true)
    try {
      const result = await adminApi.archiveOrphanSkills()
      toast.success(t('admin.release.orphan.toast.archived', { count: result.archived }))
      setConfirmOpen(false)
      await load()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.release.orphan.toast.archiveFailed'))
    } finally {
      setArchiving(false)
    }
  }

  const totalOrphans = data
    ? Object.values(data).reduce((sum, group) => sum + group.total, 0)
    : 0

  if (!canRead) {
    return (
      <div className="space-y-4">
        <div>
          <h3 className="text-base font-medium">{t('admin.release.orphan.title')}</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {t('admin.release.orphan.description', { count: totalOrphans })}
          </p>
        </div>
        <p className="py-12 text-center text-sm text-muted-foreground">
          {t('admin.release.orphan.noReadPermission')}
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-medium">{t('admin.release.orphan.title')}</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {t('admin.release.orphan.description', { count: totalOrphans })}
          </p>
          {!canWrite && (
            <p className="mt-0.5 text-xs text-muted-foreground">
              {t('admin.release.orphan.readonlyHint')}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2">
          {canWrite && (
            <Button
              variant="outline"
              size="sm"
              disabled={loading || !data || data.skills.total === 0}
              onClick={() => setConfirmOpen(true)}
            >
              <Archive className="mr-1 h-4 w-4" />
              {t('admin.release.orphan.action.archive')}
            </Button>
          )}
          <Button variant="outline" size="sm" onClick={() => void refresh()} disabled={loading || refreshing}>
            <RefreshIcon spinning={refreshing} className="mr-1 h-4 w-4" />
            {t('admin.release.action.refresh')}
          </Button>
        </div>
      </div>

      <RefreshableContent refreshing={refreshing && data !== null}>
        {loading && !data ? (
          <p className={cn('py-12 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('common.loading')}</p>
        ) : error ? (
          <div className={cn('flex flex-col items-center gap-2 py-12 text-sm text-destructive', motionEnabled && 'motion-fade-up')}>
            <p>{error}</p>
            <Button variant="outline" size="sm" onClick={() => void load()}>{t('common.retry')}</Button>
          </div>
        ) : data ? (
          <div className={cn('grid grid-cols-1 gap-3 md:grid-cols-2', motionEnabled && 'motion-fade-up')}>
            {GROUPS.map((group, index) => (
              <GroupCard
                key={group.key}
                label={t(group.labelKey)}
                hint={t(group.hintKey)}
                countLabel={t('admin.release.orphan.itemCount', { count: data[group.key].total })}
                group={data[group.key]}
                index={index}
              />
            ))}
          </div>
        ) : null}
      </RefreshableContent>

      <ConfirmDialog
        open={confirmOpen}
        onOpenChange={setConfirmOpen}
        title={t('admin.release.orphan.action.archive')}
        description={t('admin.release.orphan.archive.confirm', {
          count: data?.skills.total ?? 0,
        })}
        confirmText={t('admin.release.orphan.archive.confirmText')}
        loading={archiving}
        onConfirm={() => void handleArchive()}
      />
    </div>
  )
}
