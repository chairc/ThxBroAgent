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
import { Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { useI18n } from '@/i18n/provider'
import { adminApi } from '@/lib/api'
import type { AdminEffectiveAccess, AdminOrganization, AdminRole, AdminUser } from '@/lib/api/types'
import { deferTask } from '@/lib/ui/defer'
import { planNameKey } from '@/lib/plan-labels'
import { isPlanExemptRole } from '@/lib/plan-exemption'
import { cn } from '@/lib/utils'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { roleDisplayName } from './role-label'

/**
 * 用户详情弹窗
 *
 * 只读展示：平台身份、组织内角色、有效权限与有效权益（计划）。
 * 有效访问仅用于查看，不参与鉴权；可按组织切换预览作用域。
 */
export function UserDetailDialog({
  user,
  onClose,
}: {
  user: AdminUser | null
  onClose: () => void
}) {
  const { t } = useI18n()
  const { isSuperAdmin, can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const [organizations, setOrganizations] = useState<AdminOrganization[]>([])
  const [platformRoles, setPlatformRoles] = useState<AdminRole[]>([])
  const [orgId, setOrgId] = useState('all')
  const [access, setAccess] = useState<AdminEffectiveAccess | null>(null)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  const [platformRoleIds, setPlatformRoleIds] = useState<string[]>([])
  const [savingRoles, setSavingRoles] = useState(false)

  const orgNameById = useMemo(
    () => Object.fromEntries(organizations.map((org) => [org.org_id, org.name])),
    [organizations],
  )

  useEffect(() => {
    if (!user) return
    deferTask(async () => {
      if (can('admin.users.read')) {
        try {
          const orgData = await adminApi.listOrganizations({ page: 1, page_size: 100 })
          setOrganizations(orgData.organizations)
        } catch {
          setOrganizations([])
        }
      } else {
        setOrganizations([])
      }
      if (can('admin.roles.read')) {
        try {
          const roleData = await adminApi.listRoles(null, 'platform')
          setPlatformRoles(roleData.roles)
        } catch {
          setPlatformRoles([])
        }
      } else {
        setPlatformRoles([])
      }
    })
  }, [can, user])

  const loadAccess = useCallback(async (userId: string, scope: string) => {
    setLoading(true)
    setFailed(false)
    try {
      const data = await adminApi.getEffectiveAccess(userId, scope === 'all' ? null : scope)
      setAccess(data)
      setPlatformRoleIds(
        data.roles.filter((role) => !role.org_id).map((role) => role.role_id),
      )
    } catch {
      setFailed(true)
      setAccess(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!user) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 关闭弹窗时清空只读预览
      setAccess(null)
      setOrgId('all')
      return
    }
    deferTask(() => loadAccess(user.user_id, orgId))
  }, [user, orgId, loadAccess])

  const savePlatformRoles = async () => {
    if (!user) return
    setSavingRoles(true)
    try {
      await adminApi.setUserRoles(user.user_id, { org_id: null, role_ids: platformRoleIds })
      toast.success(t('admin.identity.userDetail.platformRolesSaved'))
      await loadAccess(user.user_id, orgId)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.roles.saveFailed'))
    } finally {
      setSavingRoles(false)
    }
  }

  return (
    <Dialog open={user !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t('admin.identity.userDetail.title', { name: user?.username ?? '' })}</DialogTitle>
          <DialogDescription>{t('admin.identity.userDetail.description')}</DialogDescription>
        </DialogHeader>

        {user && (
          <div className="space-y-4">
            <div className="grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <p className="text-xs text-muted-foreground">{t('admin.identity.userDetail.username')}</p>
                <p className="truncate">{user.username}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">{t('admin.identity.userDetail.platformRole')}</p>
                <Badge variant="outline">{user.role}</Badge>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">{t('admin.identity.userDetail.email')}</p>
                <p className="truncate">{user.email || '-'}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">{t('admin.identity.userDetail.phone')}</p>
                <p>{user.phone || '-'}</p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs text-muted-foreground">{t('admin.identity.userDetail.scope')}</span>
              <Select value={orgId} onValueChange={setOrgId}>
                <SelectTrigger className="h-8 w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">{t('admin.identity.userDetail.scopeAll')}</SelectItem>
                  {organizations.map((org) => (
                    <SelectItem key={org.org_id} value={org.org_id}>{org.name}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {loading ? (
              <div className="flex items-center gap-2 py-6 text-sm text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
                {t('admin.identity.loading')}
              </div>
            ) : failed ? (
              <p className="py-4 text-sm text-muted-foreground">{t('admin.identity.userDetail.loadFailed')}</p>
            ) : access ? (
              <div className="space-y-3">
                {/* 平台角色授予为超管专属路由（SUPER_ADMIN_ONLY_ROUTES），按身份显隐 */}
                {isSuperAdmin && (
                  <section>
                    <p className="mb-1 text-xs font-medium text-muted-foreground">
                      {t('admin.identity.userDetail.platformRoles')}
                    </p>
                    <div className={cn('flex flex-wrap gap-3 rounded-md border p-2', motionEnabled && 'motion-fade-up')}>
                      {platformRoles.filter((role) => !role.is_system).map((role, index) => (
                        <label
                          key={role.role_id}
                          className={cn('flex cursor-pointer items-center gap-1.5 text-xs', motionEnabled && 'motion-list-item')}
                          style={
                            motionEnabled
                              ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                              : undefined
                          }
                        >
                          <input
                            type="checkbox"
                            className="accent-primary"
                            checked={platformRoleIds.includes(role.role_id)}
                            onChange={() => setPlatformRoleIds((current) => (
                              current.includes(role.role_id)
                                ? current.filter((id) => id !== role.role_id)
                                : [...current, role.role_id]
                            ))}
                          />
                          {roleDisplayName(t, role)}
                        </label>
                      ))}
                      <Button size="sm" className="ml-auto" onClick={() => void savePlatformRoles()} disabled={savingRoles}>
                        {savingRoles ? t('admin.identity.saving') : t('admin.identity.save')}
                      </Button>
                    </div>
                  </section>
                )}

                <section>
                  <p className="mb-1 text-xs font-medium text-muted-foreground">
                    {t('admin.identity.userDetail.roles')}
                  </p>
                  {access.roles.length === 0 ? (
                    <p className="text-xs text-muted-foreground">{t('admin.identity.userDetail.rolesEmpty')}</p>
                  ) : (
                    <div className={cn('flex flex-wrap gap-1.5', motionEnabled && 'motion-fade-up')}>
                      {access.roles.map((role, index) => (
                        <Badge
                          key={`${role.role_id}-${role.org_id ?? 'platform'}`}
                          variant="secondary"
                          className={cn(motionEnabled && 'motion-list-item')}
                          style={
                            motionEnabled
                              ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                              : undefined
                          }
                        >
                          {roleDisplayName(t, {
                            key: role.key, name: role.name, scope: 'organization',
                          })}
                          {role.org_id ? ` · ${orgNameById[role.org_id] ?? role.org_id}` : ` · ${t('admin.identity.userDetail.platformScope')}`}
                        </Badge>
                      ))}
                    </div>
                  )}
                </section>

                <section>
                  <p className="mb-1 text-xs font-medium text-muted-foreground">
                    {t('admin.identity.userDetail.permissions', { count: access.permissions.length })}
                  </p>
                  {access.permissions.length === 0 ? (
                    <p className="text-xs text-muted-foreground">{t('admin.identity.userDetail.permissionsEmpty')}</p>
                  ) : (
                    <div className={cn('max-h-[140px] overflow-y-auto rounded-md border p-2', motionEnabled && 'motion-fade-up')}>
                      <div className="flex flex-wrap gap-1">
                        {access.permissions.map((code, index) => (
                          <span
                            key={code}
                            className={cn('rounded bg-muted px-1.5 py-0.5 font-mono text-xs', motionEnabled && 'motion-list-item')}
                            style={
                              motionEnabled
                                ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                                : undefined
                            }
                          >
                            {code}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </section>

                <section>
                  <p className="mb-1 text-xs font-medium text-muted-foreground">
                    {t('admin.identity.userDetail.entitlements')}
                  </p>
                  <div className="rounded-md border p-2 text-xs">
                    <p className="mb-1 flex flex-wrap items-center gap-1.5">
                      {t('admin.identity.userDetail.plan')}: <span className="font-medium">{(() => {
                        const planName = access.entitlements.plan_name
                        const key = planName ? planNameKey(planName) : null
                        if (key) return t(key)
                        return planName ?? access.entitlements.plan_key ?? '-'
                      })()}</span>
                      {' · '}
                      {t('admin.identity.userDetail.source')}: {access.entitlements.source}
                      {(access.entitlements.exempt ?? isPlanExemptRole(access.platform_role)) && (
                        <Badge variant="secondary" className="whitespace-nowrap text-xs font-normal">
                          {t('admin.identity.userDetail.planExempt')}
                        </Badge>
                      )}
                    </p>
                    {Object.entries(access.entitlements.values).length === 0 ? (
                      <p className="text-muted-foreground">{t('admin.identity.userDetail.entitlementsEmpty')}</p>
                    ) : (
                      <ul className={cn('grid gap-0.5 sm:grid-cols-2', motionEnabled && 'motion-fade-up')}>
                        {Object.entries(access.entitlements.values).map(([key, value], index) => (
                          <li
                            key={key}
                            className={cn('flex justify-between gap-2', motionEnabled && 'motion-list-item')}
                            style={
                              motionEnabled
                                ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                                : undefined
                            }
                          >
                            <span className="truncate font-mono text-xs text-muted-foreground">{key}</span>
                            <span className="shrink-0">{String(value)}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </section>
              </div>
            ) : null}
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
