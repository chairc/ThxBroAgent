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
 * 删除用户确认弹窗
 *
 * 打开时预检目标用户的资产影响面, 展示处置方案与放行勾选项;
 * 确认后携带显式确认位与放行位提交删除, 汇总处置结果并通知调用方刷新列表。
 */
import { useEffect, useState, type CSSProperties } from 'react'
import { Badge } from '@/components/ui/badge'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { toast } from 'sonner'
import { adminApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'
import { useI18n } from '@/i18n/provider'
import type { AdminAssetImpact, AdminUser } from '@/lib/api/types'

/** 删除前预检是否存在需要提示的自建资产 */
function hasDeleteImpact(impact: AdminAssetImpact): boolean {
  return Boolean(
    impact.bots.total
    || impact.mcp_servers
    || impact.a2a_servers
    || impact.skills_personal
    || impact.inbound_clients.total,
  )
}

/**
 * 资产处置方案清单
 *
 * Args:
 *   impact: 预检得到的资产影响面, 无处置项时不渲染
 */
function DeleteDispositionList({ impact }: { impact: AdminAssetImpact }) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  if (impact.disposition.length === 0) return null
  return (
    <>
      <span className="mt-2 block text-destructive">
        {t('admin.users.delete.dispositionTitle')}
      </span>
      <ul className={cn('mt-1 space-y-1 text-xs', motionEnabled && 'motion-fade-up')}>
        {impact.disposition.map((item, index) => (
          <li
            key={item.asset_type}
            className={cn('flex items-center justify-between gap-2', motionEnabled && 'motion-list-item')}
            style={
              motionEnabled
                ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                : undefined
            }
          >
            <span>
              {item.label} × {item.total}
              {item.detail ? t('admin.users.delete.detailWrap', { detail: item.detail }) : ''}
            </span>
            <Badge variant="outline">{item.action_label}</Badge>
          </li>
        ))}
      </ul>
    </>
  )
}

/**
 * 删除确认描述内容
 *
 * Args:
 *   username: 待删除用户名
 *   impact: 资产影响面, 未加载完成时为 null
 *   archiveAssets: 是否已勾选归档并转交全部资产
 */
function DeleteImpactDescription({
  username,
  impact,
  archiveAssets,
}: {
  username: string
  impact: AdminAssetImpact | null
  archiveAssets: boolean
}) {
  const { t } = useI18n()
  return (
    <>
      {t('admin.users.delete.confirmDescription', { name: username })}
      {impact && <DeleteDispositionList impact={impact} />}
      {impact && hasDeleteImpact(impact) && !archiveAssets && (
        <span className="mt-2 block">
          {t('admin.users.delete.archiveRequired')}
        </span>
      )}
    </>
  )
}

/**
 * 删除处置放行选项
 *
 * Args:
 *   impact: 资产影响面, 无自建资产时不渲染
 *   archiveAssets: 是否归档并转交全部资产
 *   onArchiveAssetsChange: 切换归档并转交
 *   forcePublic: 是否放行公开 Bot
 *   onForcePublicChange: 切换放行公开 Bot
 *   revokeInbound: 是否吊销活跃入站凭证
 *   onRevokeInboundChange: 切换吊销活跃入站凭证
 */
function DeleteDispositionOptions({
  impact,
  archiveAssets,
  onArchiveAssetsChange,
  forcePublic,
  onForcePublicChange,
  revokeInbound,
  onRevokeInboundChange,
}: {
  impact: AdminAssetImpact | null
  archiveAssets: boolean
  onArchiveAssetsChange: (checked: boolean) => void
  forcePublic: boolean
  onForcePublicChange: (checked: boolean) => void
  revokeInbound: boolean
  onRevokeInboundChange: (checked: boolean) => void
}) {
  const { t } = useI18n()
  if (!impact || !hasDeleteImpact(impact)) return null
  return (
    <div className="space-y-2 rounded-md border p-3 text-sm">
      <label className="flex cursor-pointer items-start gap-2">
        <input
          type="checkbox"
          className="mt-0.5 accent-destructive-600"
          checked={archiveAssets}
          onChange={(event) => onArchiveAssetsChange(event.target.checked)}
        />
        <span>
          <span className="font-medium">{t('admin.users.delete.archiveTitle')}</span>
          <span className="mt-0.5 block text-xs text-muted-foreground">
            {t('admin.users.delete.archiveHint')}
          </span>
        </span>
      </label>
      {!archiveAssets
        && (impact.bots.public > 0 || impact.inbound_clients.active_last_30d > 0) && (
        <div className="space-y-2 border-t pt-2">
          {impact.bots.public > 0 && (
            <label className="flex cursor-pointer items-start gap-2">
              <input
                type="checkbox"
                className="mt-0.5 accent-destructive-600"
                checked={forcePublic}
                onChange={(event) => onForcePublicChange(event.target.checked)}
              />
              <span>
                {t('admin.users.delete.forcePublic', { count: impact.bots.public })}
              </span>
            </label>
          )}
          {impact.inbound_clients.active_last_30d > 0 && (
            <label className="flex cursor-pointer items-start gap-2">
              <input
                type="checkbox"
                className="mt-0.5 accent-destructive-600"
                checked={revokeInbound}
                onChange={(event) => onRevokeInboundChange(event.target.checked)}
              />
              <span>
                {t('admin.users.delete.revokeInbound', {
                  count: impact.inbound_clients.active_last_30d,
                })}
              </span>
            </label>
          )}
        </div>
      )}
    </div>
  )
}

/** 删除用户确认弹窗入参 */
type DeleteUserDialogProps = Readonly<{
  /** 待删除用户 */
  user: AdminUser
  /** 关闭弹窗(取消或提交结束) */
  onClose: () => void
  /** 删除成功通知(父组件据此刷新列表或回退页码) */
  onDeleted: () => void
}>

/**
 * 删除用户确认弹窗
 *
 * 仅在待删除用户存在时挂载, 卸载即重置影响面与放行勾选。
 *
 * Args:
 *   user: 待删除用户
 *   onClose: 关闭弹窗回调
 *   onDeleted: 删除成功回调
 */
export function DeleteUserDialog({ user, onClose, onDeleted }: DeleteUserDialogProps) {
  const { t } = useI18n()
  const [deleting, setDeleting] = useState(false)
  /** 删除前资产影响面(加载完成后在弹窗内展示清单) */
  const [deleteImpact, setDeleteImpact] = useState<AdminAssetImpact | null>(null)
  /** 删除放行位: 公开Bot(需超管显式确认) */
  const [deleteForcePublic, setDeleteForcePublic] = useState(false)
  /** 删除放行位: 吊销近30天活跃入站凭证 */
  const [deleteRevokeInbound, setDeleteRevokeInbound] = useState(false)
  /** 删除处置: 归档并转交全部资产(资源级处置, 覆盖上面两个放行位) */
  const [deleteArchiveAssets, setDeleteArchiveAssets] = useState(false)

  useEffect(() => {
    let alive = true
    adminApi.getUserAssetImpact(user.user_id)
      .then((impact) => {
        if (alive) setDeleteImpact(impact)
      })
      .catch(() => {
        // 预检失败不阻断删除流程,后端仍会做硬阻断并返回可读原因
      })
    return () => {
      alive = false
    }
  }, [user.user_id])

  /** 确认删除(弹窗确认按钮) */
  const handleDelete = async () => {
    setDeleting(true)
    try {
      // 弹窗内已展示影响面, 显式回填目标用户ID作为确认位; 放行位按勾选结果传递
      const result = await adminApi.deleteUser(user.user_id, {
        confirmUserId: user.user_id,
        archiveAssets: deleteArchiveAssets,
        forcePublic: !deleteArchiveAssets && deleteForcePublic,
        revokeInbound: !deleteArchiveAssets && deleteRevokeInbound,
      })
      const disposed = [
        result.bots_archived_transferred > 0
          && t('admin.users.delete.botsArchived', { count: result.bots_archived_transferred }),
        result.mcp_servers_disabled_transferred > 0
          && t('admin.users.delete.mcpTransferred', { count: result.mcp_servers_disabled_transferred }),
        result.a2a_servers_disabled_transferred > 0
          && t('admin.users.delete.a2aTransferred', { count: result.a2a_servers_disabled_transferred }),
        result.skills_archived > 0
          && t('admin.users.delete.skillsArchived', { count: result.skills_archived }),
        result.inbound_clients_revoked > 0
          && t('admin.users.delete.inboundRevoked', { count: result.inbound_clients_revoked }),
      ].filter(Boolean)
      toast.success(disposed.length > 0
        ? t('admin.users.delete.successWithDisposition', {
            items: disposed.join(t('admin.users.delete.dispositionSeparator')),
          })
        : t('admin.users.delete.success'))
      onDeleted()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.users.delete.failed'))
    } finally {
      setDeleting(false)
      onClose()
    }
  }

  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      description={(
        <DeleteImpactDescription
          username={user.username}
          impact={deleteImpact}
          archiveAssets={deleteArchiveAssets}
        />
      )}
      loading={deleting}
      onConfirm={handleDelete}
    >
      <DeleteDispositionOptions
        impact={deleteImpact}
        archiveAssets={deleteArchiveAssets}
        onArchiveAssetsChange={setDeleteArchiveAssets}
        forcePublic={deleteForcePublic}
        onForcePublicChange={setDeleteForcePublic}
        revokeInbound={deleteRevokeInbound}
        onRevokeInboundChange={setDeleteRevokeInbound}
      />
    </ConfirmDialog>
  )
}
