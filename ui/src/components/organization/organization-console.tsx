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

import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import Link from 'next/link'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { Building2, Loader2, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { planNameKey } from '@/lib/plan-labels'
import { useUiFeatures } from '@/hooks/use-ui-features'
import type { UiFeatures } from '@/lib/api/features'
import {
  organizationApi,
  type OrganizationAuditEvent,
  type OrganizationInfo,
  type OrganizationMember,
  type OrganizationPermission,
  type OrganizationRole,
} from '@/lib/api/organization'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { cn } from '@/lib/utils'
import { deferTask } from '@/lib/ui/defer'
import { playContentEnter } from '@/lib/ui/motion-transition'
import {
  parseOrganizationView,
  resolveOrganizationView,
  visibleOrganizationViews,
  type OrganizationViewKey,
} from './organization-navigation'

/** 作用面 → 文案键（未知作用面回退原始取值） */
const SURFACE_LABEL_KEYS: Readonly<Record<string, MessageKey>> = {
  admin: 'admin.identity.permissions.surface.admin',
  organization: 'admin.identity.permissions.surface.organization',
  business: 'admin.identity.permissions.surface.business',
  retired: 'admin.identity.permissions.surface.retired',
}

/** 组织权限码前缀白名单：即使服务端误返回平台码也不展示 */
function isOrganizationScopedCode(code: string): boolean {
  return !code.startsWith('admin.') && !code.startsWith('page.admin.')
}

/**
 * 组织控制台外壳
 *
 * 独立于 `/admin`：只请求 `/organization/**`，按 `page.organization.*` 裁剪分区，
 * 功能开关关闭时展示禁用说明并保留返回系统管理的入口。
 */
export function OrganizationConsole() {
  const { t } = useI18n()
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()
  const { can } = useAuth()
  const features = useUiFeatures() as UiFeatures & { organization_console?: boolean }
  const enabled = features.organization_console ?? false

  const [organizations, setOrganizations] = useState<OrganizationInfo[]>([])
  const [orgId, setOrgId] = useState('')
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)

  const views = useMemo(() => visibleOrganizationViews(can), [can])
  const view = resolveOrganizationView(parseOrganizationView(searchParams.get('view')), views)
  const activeOrg = organizations.find((item) => item.org_id === orgId) ?? organizations[0] ?? null
  const { enabled: motionEnabled } = useMotion()
  /** 分区内容容器: 切换 ?view= 时播放入场过渡 */
  const contentRef = useRef<HTMLDivElement>(null)
  /** 上一次分区取值: 首次挂载不播放 */
  const previousViewRef = useRef(view)

  const load = useCallback(async () => {
    setLoading(true)
    setFailed(false)
    try {
      const items = await organizationApi.listManageable()
      setOrganizations(items)
      setOrgId((current) => (
        items.some((item) => item.org_id === current) ? current : (items[0]?.org_id ?? '')
      ))
    } catch {
      setFailed(true)
      setOrganizations([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!enabled) return
    deferTask(load)
  }, [enabled, load])

  // 分区切换动效: 与后台其他子视图共用同一入场过渡
  useEffect(() => {
    if (previousViewRef.current === view) return
    previousViewRef.current = view
    if (!motionEnabled) return
    playContentEnter(contentRef.current)
  }, [view, motionEnabled])

  const changeView = (next: OrganizationViewKey) => {
    const params = new URLSearchParams(searchParams.toString())
    params.set('view', next)
    router.replace(`${pathname}?${params.toString()}`, { scroll: false })
  }

  if (!enabled) {
    return (
      <div className="flex h-full items-center justify-center p-6">
        <div className="max-w-md space-y-3 text-center">
          <Building2 className="mx-auto h-10 w-10 text-muted-foreground" aria-hidden />
          <h1 className="text-lg font-semibold">{t('organization.disabled.title')}</h1>
          <p className="text-sm text-muted-foreground">{t('organization.disabled.description')}</p>
          <Button asChild variant="outline">
            <Link href="/admin">{t('organization.backToAdmin')}</Link>
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-4 p-6">
      <header className="space-y-1">
        <h1 className="flex items-center gap-2 text-lg font-semibold">
          <Building2 className="h-5 w-5 text-muted-foreground" aria-hidden />
          {t('organization.title')}
        </h1>
        <p className="text-sm text-muted-foreground">{t('organization.subtitle')}</p>
      </header>

      {loading ? (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
          {t('common.loading')}
        </div>
      ) : failed ? (
        <p className="text-sm text-muted-foreground">{t('organization.loadFailed')}</p>
      ) : organizations.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('organization.noOrganizations')}</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <Select value={activeOrg?.org_id ?? ''} onValueChange={setOrgId}>
              <SelectTrigger className="h-9 w-64" aria-label={t('organization.selectOrganization')}>
                <SelectValue placeholder={t('organization.selectOrganization')} />
              </SelectTrigger>
              <SelectContent>
                {organizations.map((item) => (
                  <SelectItem key={item.org_id} value={item.org_id}>{item.name}</SelectItem>
                ))}
              </SelectContent>
            </Select>
            {views.length > 1 && (
              <nav className="flex flex-wrap gap-1" aria-label={t('organization.title')}>
                {views.map((item) => (
                  <button
                    key={item.value}
                    type="button"
                    aria-current={item.value === view ? 'page' : undefined}
                    onClick={() => changeView(item.value)}
                    className={cn(
                      'cursor-pointer rounded-md px-3 py-1.5 text-sm transition-colors',
                      item.value === view
                        ? 'bg-primary text-primary-foreground'
                        : 'text-muted-foreground hover:bg-accent',
                    )}
                  >
                    {t(item.labelKey)}
                  </button>
                ))}
              </nav>
            )}
          </div>

          {activeOrg && (
            <div ref={contentRef} className="min-h-0 flex-1 overflow-y-auto">
              {view === 'overview' && <OrganizationOverview organization={activeOrg} />}
              {view === 'members' && <OrganizationMembers orgId={activeOrg.org_id} />}
              {view === 'roles' && <OrganizationRoles orgId={activeOrg.org_id} />}
              {view === 'permissions' && <OrganizationPermissions orgId={activeOrg.org_id} />}
              {view === 'audit' && <OrganizationAudit orgId={activeOrg.org_id} />}
            </div>
          )}
        </>
      )}
    </div>
  )
}

/** 概览分区 */
function OrganizationOverview({ organization }: { organization: OrganizationInfo }) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const planKey = organization.plan_name ? planNameKey(organization.plan_name) : null
  const planLabel = organization.plan_key
    ? (organization.plan_name
      ? (planKey ? t(planKey) : organization.plan_name)
      : organization.plan_key)
    : '-'
  const rows: Array<[string, string]> = [
    [t('organization.overview.name'), organization.name],
    [t('organization.overview.slug'), organization.slug],
    [t('organization.overview.status'), organization.status],
    [t('organization.overview.memberCount'), String(organization.member_count)],
    [t('organization.overview.plan'), planLabel],
  ]
  return (
    <dl className={cn('grid max-w-xl grid-cols-[9rem_1fr] gap-y-2 rounded-lg border p-4 text-sm', motionEnabled && 'motion-fade-up')}>
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-muted-foreground">{label}</dt>
          <dd className="font-medium">{value}</dd>
        </div>
      ))}
    </dl>
  )
}

/** 成员分区 */
function OrganizationMembers({ orgId }: { orgId: string }) {
  const { t } = useI18n()
  const { can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const [members, setMembers] = useState<OrganizationMember[]>([])
  const [loading, setLoading] = useState(true)
  const [removeTarget, setRemoveTarget] = useState<OrganizationMember | null>(null)
  const canRemove = can('org.member.remove', orgId)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await organizationApi.listMembers(orgId)
      setMembers(data.members ?? [])
    } catch {
      toast.error(t('organization.loadFailed'))
      setMembers([])
    } finally {
      setLoading(false)
    }
  }, [orgId, t])

  useEffect(() => {
    deferTask(load)
  }, [load])

  const remove = async () => {
    if (!removeTarget) return
    try {
      await organizationApi.removeMember(orgId, removeTarget.user_id)
      toast.success(t('organization.members.removed'))
      setRemoveTarget(null)
      await load()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('organization.loadFailed'))
    }
  }

  if (loading) return <p className="text-sm text-muted-foreground">{t('common.loading')}</p>
  if (members.length === 0) {
    return <p className={cn('text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('organization.members.empty')}</p>
  }

  return (
    <>
      <ul className={cn('divide-y rounded-lg border', motionEnabled && 'motion-fade-up')}>
        {members.map((member, index) => (
          <li
            key={member.user_id}
            className={cn('flex flex-wrap items-center gap-2 px-3 py-2 text-sm', motionEnabled && 'motion-list-item')}
            style={
              motionEnabled
                ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                : undefined
            }
          >
            <span className="font-medium">{member.username}</span>
            <span className="text-xs text-muted-foreground">{member.platform_role}</span>
            <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">
              {member.roles.map((role) => role.name).join(', ')}
            </span>
            {canRemove && (
              <Button
                variant="ghost"
                size="icon"
                className="h-8 w-8 text-destructive"
                title={t('organization.members.remove')}
                onClick={() => setRemoveTarget(member)}
              >
                <Trash2 className="h-4 w-4" />
              </Button>
            )}
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={removeTarget !== null}
        onOpenChange={(open) => !open && setRemoveTarget(null)}
        title={t('organization.members.remove')}
        description={t('organization.members.removeConfirm', {
          name: removeTarget?.username ?? '',
        })}
        confirmText={t('organization.members.remove')}
        destructive
        onConfirm={() => void remove()}
      />
    </>
  )
}

/** 角色分区 */
function OrganizationRoles({ orgId }: { orgId: string }) {
  const { t } = useI18n()
  const { can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const [roles, setRoles] = useState<OrganizationRole[]>([])
  const [loading, setLoading] = useState(true)
  const [deleteTarget, setDeleteTarget] = useState<OrganizationRole | null>(null)
  const canManage = can('org.role.manage', orgId)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await organizationApi.listRoles(orgId)
      setRoles(data.roles ?? [])
    } catch {
      toast.error(t('organization.loadFailed'))
      setRoles([])
    } finally {
      setLoading(false)
    }
  }, [orgId, t])

  useEffect(() => {
    deferTask(load)
  }, [load])

  const remove = async () => {
    if (!deleteTarget) return
    try {
      await organizationApi.deleteRole(orgId, deleteTarget.role_id)
      toast.success(t('organization.roles.deleted'))
      setDeleteTarget(null)
      await load()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('organization.loadFailed'))
    }
  }

  if (loading) return <p className="text-sm text-muted-foreground">{t('common.loading')}</p>

  return (
    <>
      <ul className={cn('divide-y rounded-lg border', motionEnabled && 'motion-fade-up')}>
        {roles.map((role, index) => (
          <li
            key={role.role_id}
            className={cn('flex flex-wrap items-center gap-2 px-3 py-2 text-sm', motionEnabled && 'motion-list-item')}
            style={
              motionEnabled
                ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                : undefined
            }
          >
            <span className="font-medium">{role.name}</span>
            <span className="text-xs text-muted-foreground">{role.key}</span>
            <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">
              {t('organization.roles.permissionCount', { count: role.permission_codes.length })}
            </span>
            {canManage && !role.is_system && (
              <Button
                variant="ghost"
                size="icon"
                className="h-8 w-8 text-destructive"
                title={t('organization.roles.delete')}
                onClick={() => setDeleteTarget(role)}
              >
                <Trash2 className="h-4 w-4" />
              </Button>
            )}
          </li>
        ))}
      </ul>
      {roles.length === 0 && (
        <p className="mt-2 text-sm text-muted-foreground">{t('organization.roles.empty')}</p>
      )}
      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title={t('organization.roles.delete')}
        description={t('organization.roles.deleteConfirm', {
          name: deleteTarget?.name ?? '',
        })}
        confirmText={t('organization.roles.delete')}
        destructive
        onConfirm={() => void remove()}
      />
    </>
  )
}

/** 权限目录分区 */
function OrganizationPermissions({ orgId }: { orgId: string }) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [permissions, setPermissions] = useState<OrganizationPermission[]>([])
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await organizationApi.listPermissions(orgId)
      setPermissions((data.permissions ?? []).filter((item) => isOrganizationScopedCode(item.code)))
    } catch {
      toast.error(t('organization.loadFailed'))
      setPermissions([])
    } finally {
      setLoading(false)
    }
  }, [orgId, t])

  useEffect(() => {
    deferTask(load)
  }, [load])

  const groups = useMemo(() => {
    const bySurface = new Map<string, OrganizationPermission[]>()
    for (const item of permissions) {
      const key = item.surface || 'business'
      bySurface.set(key, [...(bySurface.get(key) ?? []), item])
    }
    return [...bySurface.entries()]
  }, [permissions])

  if (loading) return <p className="text-sm text-muted-foreground">{t('common.loading')}</p>
  if (permissions.length === 0) {
    return <p className="text-sm text-muted-foreground">{t('organization.permissions.empty')}</p>
  }

  return (
    <div className={cn('space-y-3', motionEnabled && 'motion-fade-up')}>
      <p className="text-xs text-muted-foreground">{t('organization.permissions.readonlyNote')}</p>
      {groups.map(([surface, items]) => (
        <section key={surface} className="rounded-lg border">
          <h3 className="border-b px-3 py-2 text-xs font-medium text-muted-foreground">
            {SURFACE_LABEL_KEYS[surface] ? t(SURFACE_LABEL_KEYS[surface]) : surface}
          </h3>
          <ul className={cn('divide-y', motionEnabled && 'motion-fade-up')}>
            {items.map((item, index) => (
              <li
                key={item.code}
                className={cn('flex flex-wrap items-center gap-2 px-3 py-2', motionEnabled && 'motion-list-item')}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                    : undefined
                }
              >
                <span className="font-mono text-xs">{item.code}</span>
                <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">
                  {item.name}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}

/** 授权审计分区 */
function OrganizationAudit({ orgId }: { orgId: string }) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [events, setEvents] = useState<OrganizationAuditEvent[]>([])
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await organizationApi.listAudit(orgId, { page: 1, page_size: 50 })
      setEvents(data.events ?? [])
    } catch {
      toast.error(t('organization.loadFailed'))
      setEvents([])
    } finally {
      setLoading(false)
    }
  }, [orgId, t])

  useEffect(() => {
    deferTask(load)
  }, [load])

  if (loading) return <p className="text-sm text-muted-foreground">{t('common.loading')}</p>
  if (events.length === 0) {
    return <p className={cn('text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('organization.audit.empty')}</p>
  }

  return (
    <div className={cn('overflow-x-auto rounded-lg border', motionEnabled && 'motion-fade-up')}>
      <table className="w-full text-left text-sm">
        <thead className="border-b text-xs text-muted-foreground">
          <tr>
            <th className="px-3 py-2 font-medium">{t('organization.audit.time')}</th>
            <th className="px-3 py-2 font-medium">{t('organization.audit.actor')}</th>
            <th className="px-3 py-2 font-medium">{t('organization.audit.action')}</th>
            <th className="px-3 py-2 font-medium">{t('organization.audit.target')}</th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {events.map((event, index) => (
            <tr
              key={event.id}
              className={cn(motionEnabled && 'motion-list-item')}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                  : undefined
              }
            >
              <td className="whitespace-nowrap px-3 py-2 text-xs text-muted-foreground">
                {event.occurred_at ?? '-'}
              </td>
              <td className="px-3 py-2 text-xs">
                {event.actor_user_id} ({event.actor_role})
              </td>
              <td className="px-3 py-2 font-mono text-xs">{event.action}</td>
              <td className="px-3 py-2 text-xs text-muted-foreground">
                {event.target_type}:{event.target_id ?? event.target_user_id ?? '-'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
