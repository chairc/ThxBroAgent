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

import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react'
import { Loader2, Pencil, Search, UserPlus, UserX } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { useI18n } from '@/i18n/provider'
import { adminApi } from '@/lib/api'
import type { AdminOrgMember, AdminRole, AdminUser } from '@/lib/api/types'
import { deferTask } from '@/lib/ui/defer'
import { useRefresh } from '@/hooks/use-refresh'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { cn } from '@/lib/utils'
import { roleDisplayName, platformIdentityName } from './role-label'
import { UserPicker } from './user-picker'

/**
 * 组织作用域用户管理
 *
 * 与平台用户管理保持同一表格视觉，但数据严格限定当前组织：
 * 仅组织成员、仅组织角色，平台身份恒为普通用户。
 */
export function OrganizationUserManagement({ orgId }: { orgId: string }) {
  const { t } = useI18n()
  const { can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const [members, setMembers] = useState<AdminOrgMember[]>([])
  const [roles, setRoles] = useState<AdminRole[]>([])
  const [loading, setLoading] = useState(true)
  const [query, setQuery] = useState('')
  const [addOpen, setAddOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<AdminOrgMember | null>(null)
  const [removeTarget, setRemoveTarget] = useState<AdminOrgMember | null>(null)
  const [busy, setBusy] = useState(false)

  const canWrite = can('org.user.write', orgId)
  const canInvite = can('org.member.invite', orgId)
  const canRemove = can('org.member.remove', orgId)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [memberData, roleData] = await Promise.all([
        adminApi.listOrganizationUsers(orgId),
        adminApi.listOrganizationRoles(orgId),
      ])
      setMembers(memberData.members)
      setRoles(roleData.roles)
    } catch {
      setMembers([])
      setRoles([])
    } finally {
      setLoading(false)
    }
  }, [orgId])

  useEffect(() => {
    deferTask(() => load())
  }, [load])

  const { refreshing, refresh } = useRefresh(load)

  const filtered = useMemo(() => {
    const keyword = query.trim().toLowerCase()
    if (!keyword) return members
    return members.filter((member) => (
      member.username.toLowerCase().includes(keyword)
      || (member.display_name ?? '').toLowerCase().includes(keyword)
      || (member.email ?? '').toLowerCase().includes(keyword)
    ))
  }, [members, query])

  const removeMember = async () => {
    if (!removeTarget) return
    setBusy(true)
    try {
      await adminApi.removeOrganizationUser(orgId, removeTarget.user_id)
      toast.success(t('admin.identity.org.removeSuccess'))
      setRemoveTarget(null)
      await load()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.org.removeFailed'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-[180px] flex-1 max-w-xs">
          <Search className="absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            className="pl-8"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t('admin.users.toolbar.searchPlaceholder')}
          />
        </div>
        {canInvite && (
          <Button size="sm" onClick={() => setAddOpen(true)}>
            <UserPlus className="mr-1 h-4 w-4" />
            {t('admin.identity.org.addMember')}
          </Button>
        )}
        <Button
          variant="outline"
          size="sm"
          onClick={() => void refresh()}
          disabled={refreshing}
        >
          <RefreshIcon spinning={refreshing} className="mr-1 h-4 w-4" />
          {t('admin.identity.refresh')}
        </Button>
      </div>

      <RefreshableContent
        refreshing={refreshing && members.length > 0}
        className="flex min-h-0 flex-1 flex-col"
        contentClassName="flex min-h-0 flex-1 flex-col"
      >
        {loading ? (
          <div className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
            {t('admin.identity.loading')}
          </div>
        ) : filtered.length === 0 ? (
          <p className={cn('py-10 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('admin.users.empty')}</p>
        ) : (
          <div className="min-h-0 flex-1 overflow-y-auto">
            <div className={cn('overflow-x-auto rounded-lg border', motionEnabled && 'motion-fade-up')}>
              <div className="grid min-w-[760px] grid-cols-[2fr_1.4fr_1.2fr_1.6fr_1fr] items-center gap-3 border-b bg-muted/50 px-4 py-2.5 text-xs font-medium text-muted-foreground">
                <span>{t('admin.users.table.username')}</span>
                <span>{t('admin.users.table.phone')}</span>
                <span>{t('admin.identity.org.platformRole')}</span>
                <span>{t('admin.identity.org.roles')}</span>
                <span className="text-right">{t('admin.users.table.actions')}</span>
              </div>
              {filtered.map((member, index) => (
                <div
                  key={member.user_id}
                  className={cn(
                    'grid min-w-[760px] grid-cols-[2fr_1.4fr_1.2fr_1.6fr_1fr] items-center gap-3 border-b px-4 py-3 last:border-b-0 transition-colors hover:bg-muted/30',
                    motionEnabled && 'motion-list-item',
                  )}
                  style={
                    motionEnabled
                      ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                      : undefined
                  }
                >
                  <div className="min-w-0">
                    <span className="block truncate text-sm font-medium">{member.username}</span>
                    {member.display_name && (
                      <span className="block truncate text-xs text-muted-foreground">{member.display_name}</span>
                    )}
                  </div>
                  <span className="truncate text-sm text-muted-foreground">{member.email || '-'}</span>
                  <Badge variant="outline" className="w-fit">
                    {platformIdentityName(t, member.platform_role)}
                  </Badge>
                  <span className="truncate text-xs text-muted-foreground">
                    {member.roles.length > 0
                      ? member.roles.map((role) => roleDisplayName(t, role)).join(', ')
                      : t('admin.identity.org.rolesEmpty')}
                  </span>
                  <div className="flex justify-end gap-1">
                    {canWrite && member.roles.every((role) => role.key !== 'owner') && (
                      <Button variant="ghost" size="sm" onClick={() => setEditTarget(member)}>
                        <Pencil className="mr-1 h-3.5 w-3.5" />
                        {t('admin.identity.org.editRoles')}
                      </Button>
                    )}
                    {canRemove && member.roles.every((role) => role.key !== 'owner') && (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="text-destructive hover:text-destructive"
                        onClick={() => setRemoveTarget(member)}
                      >
                        <UserX className="h-3.5 w-3.5" />
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </RefreshableContent>

      <MemberRoleDialog
        open={addOpen}
        onOpenChange={setAddOpen}
        orgId={orgId}
        roles={roles}
        onSaved={() => void load()}
      />
      <MemberRoleDialog
        open={editTarget !== null}
        onOpenChange={(open) => !open && setEditTarget(null)}
        orgId={orgId}
        roles={roles}
        member={editTarget}
        onSaved={() => void load()}
      />

      <ConfirmDialog
        open={removeTarget !== null}
        onOpenChange={(open) => !open && setRemoveTarget(null)}
        title={t('admin.identity.org.removeConfirmTitle')}
        description={t('admin.identity.org.removeConfirmDescription', {
          name: removeTarget?.username ?? '',
        })}
        confirmText={t('admin.identity.org.remove')}
        loading={busy}
        onConfirm={() => void removeMember()}
      />
    </div>
  )
}

/** 添加成员或编辑成员组织角色 */
function MemberRoleDialog({
  open,
  onOpenChange,
  orgId,
  roles,
  member,
  onSaved,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  orgId: string
  roles: AdminRole[]
  member?: AdminOrgMember | null
  onSaved: () => void
}) {
  const { t } = useI18n()
  const [user, setUser] = useState<AdminUser | null>(null)
  const [roleIds, setRoleIds] = useState<string[]>([])
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 打开弹窗时重置表单属于外部可见状态同步
    setUser(null)
    setRoleIds(member?.role_ids ?? [])
    setError('')
  }, [open, member])

  const save = async () => {
    if (!member && !user) {
      setError(t('admin.identity.org.importMissing', { field: t('admin.identity.org.searchUser') }))
      return
    }
    setSaving(true)
    try {
      if (member) {
        await adminApi.updateOrganizationUser(orgId, member.user_id, roleIds)
        toast.success(t('admin.identity.org.rolesUpdated'))
      } else if (user) {
        await adminApi.addOrganizationUser(orgId, { user_id: user.user_id, role_ids: roleIds })
        toast.success(t('admin.identity.org.addSuccess'))
      }
      onOpenChange(false)
      onSaved()
    } catch (err) {
      const message = err instanceof Error ? err.message : t('admin.identity.org.addFailed')
      setError(message)
      toast.error(message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {member ? t('admin.identity.org.editRoles') : t('admin.identity.org.addMember')}
          </DialogTitle>
          <DialogDescription>
            {member ? member.username : t('admin.identity.org.detailHint')}
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          {!member && (
            <div className="space-y-1.5">
              <Label htmlFor="org-member-user">{t('admin.identity.org.searchUser')}</Label>
              <UserPicker
                id="org-member-user"
                orgId={orgId}
                searchMode="exact"
                value={user}
                onChange={setUser}
              />
            </div>
          )}
          <div className="flex flex-wrap gap-3">
            {roles.map((role) => (
              <label key={role.role_id} className="flex cursor-pointer items-center gap-1.5 text-xs">
                <input
                  type="checkbox"
                  className="accent-primary"
                  checked={roleIds.includes(role.role_id)}
                  disabled={role.key === 'owner'}
                  onChange={() => setRoleIds((current) => (
                    current.includes(role.role_id)
                      ? current.filter((id) => id !== role.role_id)
                      : [...current, role.role_id]
                  ))}
                />
                {roleDisplayName(t, role)}
              </label>
            ))}
          </div>
          {error && <p className="text-xs text-destructive">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('admin.identity.cancel')}
          </Button>
          <Button onClick={() => void save()} disabled={saving || (!member && !user)}>
            {saving ? t('admin.identity.saving') : t('admin.identity.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
