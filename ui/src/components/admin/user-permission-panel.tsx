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
import { Download, KeyRound, Loader2, Search } from 'lucide-react'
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
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { adminApi } from '@/lib/api'
import type {
  AdminPermission,
  AdminPermissionListData,
  AdminRole,
} from '@/lib/api/types'
import { deferTask } from '@/lib/ui/defer'
import { downloadCsv, serializeCsv } from '@/lib/identity/csv'
import { cn } from '@/lib/utils'
import { useRefresh } from '@/hooks/use-refresh'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { permissionCategoryKey } from './permission-category'
import { permissionText } from './permission-label'
import { filterRolePermissionCatalog, filterRolePermissionCodes } from './role-permission-scope'
import { roleDisplayName } from './role-label'

/** 渲染权限分类文案 */
function renderCategoryLabel(
  translate: (key: MessageKey) => string,
  category: string,
): string {
  const key = permissionCategoryKey(category)
  return key ? translate(key) : category
}

/** 权限码作用面分组顺序 */
const SURFACE_ORDER = ['admin', 'organization', 'business', 'retired'] as const

/** 作用面内分类的展示顺序（未列出的分类排在末尾） */
const CATEGORY_ORDER = ['page', 'admin', 'organization', 'asset', 'library', 'session', 'billing'] as const

/** 作用面 → 文案键 */
const SURFACE_LABEL_KEYS: Readonly<Record<string, MessageKey>> = {
  admin: 'admin.identity.permissions.surface.admin',
  organization: 'admin.identity.permissions.surface.organization',
  business: 'admin.identity.permissions.surface.business',
  retired: 'admin.identity.permissions.surface.retired',
}

/** 分类在作用面内的展示序；未知分类排在已列出分类之后 */
function categoryRank(category: string): number {
  const index = (CATEGORY_ORDER as readonly string[]).indexOf(category)
  return index === -1 ? CATEGORY_ORDER.length : index
}

/** 渲染作用面文案 */
function renderSurfaceLabel(
  translate: (key: MessageKey) => string,
  surface: string,
): string {
  const key = SURFACE_LABEL_KEYS[surface]
  return key ? translate(key) : surface
}

/** 权限码作用面（缺省按业务资源归类） */
function surfaceOf(permission: AdminPermission): string {
  return permission.surface ?? 'business'
}

/**
 * 权限目录分区
 *
 * 权限码是动作许可的最小单位，不能直接授予用户；本分区提供目录浏览与搜索，
 * 并通过「分配权限」弹窗把权限码勾选给某个组织角色（组织系统角色只读）。
 */
export function UserPermissionPanel({ orgId }: { orgId?: string | null }) {
  const { t } = useI18n()
  const { can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const [catalog, setCatalog] = useState<AdminPermissionListData | null>(null)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('all')
  const [surface, setSurface] = useState('all')
  const [assignOpen, setAssignOpen] = useState(false)

  // 目录读取：平台按 admin.permissions.read，组织按 org.read；分配权限 = 更新角色权限码
  const canRead = orgId ? can('org.read', orgId) : can('admin.permissions.read')
  const canWrite = orgId
    ? can('org.role.manage', orgId)
    : can('admin.roles.write')
  const canAssign = orgId ? canWrite : canWrite && can('admin.roles.read')

  const load = useCallback(async () => {
    if (!canRead) {
      setCatalog(null)
      setFailed(false)
      setLoading(false)
      return
    }
    setLoading(true)
    setFailed(false)
    try {
      setCatalog(orgId
        ? await adminApi.listOrganizationPermissions(orgId)
        : await adminApi.listPermissions())
    } catch {
      setFailed(true)
      setCatalog(null)
    } finally {
      setLoading(false)
    }
  }, [canRead, orgId])

  useEffect(() => {
    deferTask(() => load())
  }, [load])

  const { refreshing, refresh } = useRefresh(load)

  const keyword = query.trim().toLowerCase()
  /** 作用面分区，分区内再按分类分组，避免页面访问类与管理类混排 */
  const groups = SURFACE_ORDER
    .map((surfaceKey) => {
      const items = (catalog?.permissions ?? []).filter((item) => (
        surfaceOf(item) === surfaceKey
        && (category === 'all' || item.category === category)
        && (!keyword
          || item.code.toLowerCase().includes(keyword)
          || item.name.toLowerCase().includes(keyword))
      ))
      const categories = [...new Set(items.map((item) => item.category))]
        .sort((a, b) => categoryRank(a) - categoryRank(b) || a.localeCompare(b))
        .map((categoryKey) => ({
          category: categoryKey,
          items: items.filter((item) => item.category === categoryKey),
        }))
      return { surface: surfaceKey, categories }
    })
    .filter((group) => (
      group.categories.length > 0 && (surface === 'all' || group.surface === surface)
    ))

  const exportPermissions = () => {
    const rows: AdminPermission[] = groups.flatMap((group) => (
      group.categories.flatMap(({ items }) => items)
    ))
    if (rows.length === 0) {
      toast.error(t('admin.identity.export.empty'))
      return
    }
    downloadCsv(
      'permissions.csv',
      serializeCsv([
        [
          t('admin.identity.permissions.csvCode'),
          t('admin.identity.permissions.csvName'),
          t('admin.identity.permissions.csvCategory'),
          t('admin.identity.permissions.csvDescription'),
        ],
        ...rows.map((item) => {
          const text = permissionText(t, item)
          return [item.code, text.name, item.category, text.description]
        }),
      ]),
    )
    toast.success(t('admin.identity.export.done', { count: rows.length }))
  }

  if (!canRead) {
    return (
      <div className="flex h-full min-h-0 flex-col gap-3">
        <p className="py-10 text-center text-sm text-muted-foreground">
          {t('admin.identity.permissions.noReadPermission')}
        </p>
      </div>
    )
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
            placeholder={t('admin.identity.permissions.searchPlaceholder')}
          />
        </div>
        <Select value={category} onValueChange={setCategory}>
          <SelectTrigger className="w-36">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">{t('admin.identity.permissions.categoryAll')}</SelectItem>
            {Object.keys(catalog?.categories ?? {}).map((key) => (
              <SelectItem key={key} value={key}>{renderCategoryLabel(t, key)}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={surface} onValueChange={setSurface}>
          <SelectTrigger className="w-36">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">{t('admin.identity.permissions.surfaceAll')}</SelectItem>
            {SURFACE_ORDER.map((key) => (
              <SelectItem key={key} value={key}>{renderSurfaceLabel(t, key)}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button variant="outline" size="sm" onClick={exportPermissions}>
          <Download className="mr-1 h-4 w-4" />
          {t('admin.identity.export')}
        </Button>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void refresh()}
          disabled={refreshing}
        >
          <RefreshIcon spinning={refreshing} className="mr-1 h-4 w-4" />
          {t('admin.identity.refresh')}
        </Button>
        <Button
          variant="outline"
          size="sm"
          onClick={() => setAssignOpen(true)}
          disabled={!catalog || !canAssign}
        >
          <KeyRound className="mr-1 h-4 w-4" />
          {t('admin.identity.permissions.assign')}
        </Button>
      </div>

      <p className="text-xs text-muted-foreground">
        {t('admin.identity.permissions.readonlyNote')}
      </p>

      <RefreshableContent
        refreshing={refreshing && groups.length > 0}
        className="flex min-h-0 flex-1 flex-col"
        contentClassName="flex min-h-0 flex-1 flex-col"
      >
      {loading ? (
        <div className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
          {t('admin.identity.loading')}
        </div>
      ) : failed ? (
        <p className="py-10 text-sm text-muted-foreground">{t('admin.identity.loadFailed')}</p>
      ) : groups.length === 0 ? (
        <p className={cn('py-10 text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('admin.identity.permissions.empty')}</p>
      ) : (
        <div className={cn('min-h-0 flex-1 space-y-3 overflow-y-auto pr-1', motionEnabled && 'motion-fade-up')}>
          {groups.map((group) => (
            <section key={group.surface} className="rounded-lg border">
              <h3 className="border-b px-3 py-2 text-xs font-medium text-muted-foreground">
                {renderSurfaceLabel(t, group.surface)}
              </h3>
              {group.categories.map(({ category: categoryKey, items }) => (
                <div key={categoryKey}>
                  <p className="border-b bg-muted/40 px-3 py-1.5 text-xs font-medium text-muted-foreground">
                    {renderCategoryLabel(t, categoryKey)}
                  </p>
                  <ul className={cn('divide-y', motionEnabled && 'motion-fade-up')}>
                    {items.map((permission, index) => {
                      const text = permissionText(t, permission)
                      return (
                        <li
                          key={permission.code}
                          className={cn('flex flex-wrap items-center gap-2 px-3 py-2', motionEnabled && 'motion-list-item')}
                          style={
                            motionEnabled
                              ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                              : undefined
                          }
                        >
                          <span className="font-mono text-xs">{permission.code}</span>
                          {permission.is_builtin && (
                            <Badge variant="outline">{t('admin.identity.permissions.builtin')}</Badge>
                          )}
                          <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">
                            {text.name}
                            {text.description ? ` · ${text.description}` : ''}
                          </span>
                          <span className="text-xs text-muted-foreground">
                            {renderCategoryLabel(t, permission.category)}
                          </span>
                        </li>
                      )
                    })}
                  </ul>
                </div>
              ))}
            </section>
          ))}
        </div>
      )}
      </RefreshableContent>

      <AssignPermissionDialog
        open={assignOpen}
        onOpenChange={setAssignOpen}
        catalog={catalog}
        orgId={orgId}
      />
    </div>
  )
}

/**
 * 为角色分配权限码
 *
 * 平台模式给平台角色配置；组织模式给当前组织角色配置。
 * 勾选后全量提交；内置 owner/admin 与平台 super_admin 只读。
 */
function AssignPermissionDialog({
  open,
  onOpenChange,
  catalog,
  orgId: scopeOrgId,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  catalog: AdminPermissionListData | null
  orgId?: string | null
}) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [roles, setRoles] = useState<AdminRole[]>([])
  const [roleId, setRoleId] = useState('')
  const [codes, setCodes] = useState<string[]>([])
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!open) return
    const request = scopeOrgId
      ? adminApi.listOrganizationRoles(scopeOrgId)
      : adminApi.listRoles(null, 'platform')
    request
      .then((data) => {
        setRoles(data.roles)
        setRoleId((current) => (
          data.roles.some((role) => role.role_id === current)
            ? current
            : (data.roles[0]?.role_id ?? '')
        ))
      })
      .catch(() => setRoles([]))
  }, [open, scopeOrgId])

  const selectedRole = roles.find((role) => role.role_id === roleId) ?? null
  const roleScope = scopeOrgId ? 'organization' : 'platform'
  /** 平台 super_admin 恒为全部权限、只读；组织内置角色名称只读但权限可配置 */
  const readOnly = Boolean(
    selectedRole && selectedRole.scope === 'platform' && selectedRole.key === 'super_admin',
  )

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 选中角色变化时同步权限草稿
    setCodes(filterRolePermissionCodes(selectedRole?.permission_codes ?? [], roleScope))
  }, [roleScope, selectedRole])

  const toggleCode = (code: string) => {
    setCodes((current) => (
      current.includes(code)
        ? current.filter((item) => item !== code)
        : [...current, code]
    ))
  }

  const save = async () => {
    if (!selectedRole || readOnly) return
    setSaving(true)
    try {
      if (selectedRole.scope === 'organization' && scopeOrgId) {
        await adminApi.updateOrganizationRole(scopeOrgId, selectedRole.role_id, { permission_codes: codes })
      } else {
        await adminApi.updateRole(selectedRole.role_id, { permission_codes: codes })
      }
      toast.success(t('admin.identity.permissions.saved'))
      onOpenChange(false)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.permissions.saveFailed'))
    } finally {
      setSaving(false)
    }
  }

  const categories = Object.entries(
    filterRolePermissionCatalog(catalog, roleScope)?.categories ?? {},
  )

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t('admin.identity.permissions.assignTitle')}</DialogTitle>
          <DialogDescription>
            {t('admin.identity.permissions.assignDescription')}
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label>{t('admin.identity.permissions.assignRole')}</Label>
            <Select value={roleId} onValueChange={setRoleId}>
              <SelectTrigger disabled={roles.length === 0}>
                <SelectValue placeholder={t('admin.identity.roles.empty')} />
              </SelectTrigger>
              <SelectContent>
                {roles.map((role) => (
                  <SelectItem key={role.role_id} value={role.role_id}>{roleDisplayName(t, role)}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {readOnly && (
            <p className="text-xs text-muted-foreground">
              {t('admin.identity.roles.readonlyHint')}
            </p>
          )}

          <div className={cn('max-h-[320px] space-y-2 overflow-y-auto', motionEnabled && 'motion-fade-up')}>
            {categories.map(([category, items]) => (
              <div key={category} className="rounded-md border p-2">
                <p className="mb-1 text-xs font-medium text-muted-foreground">
                  {renderCategoryLabel(t, category)}
                </p>
                <div className={cn('grid gap-1.5 sm:grid-cols-2', motionEnabled && 'motion-fade-up')}>
                  {items.map((permission, index) => (
                    <label
                      key={permission.code}
                      className={cn('flex cursor-pointer items-center gap-2 text-xs', motionEnabled && 'motion-list-item')}
                      style={
                        motionEnabled
                          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                          : undefined
                      }
                    >
                      <input
                        type="checkbox"
                        className="accent-primary"
                        checked={codes.includes(permission.code)}
                        disabled={readOnly}
                        onChange={() => toggleCode(permission.code)}
                      />
                      <span className="truncate font-mono">{permission.code}</span>
                    </label>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('admin.identity.cancel')}
          </Button>
          <Button onClick={() => void save()} disabled={saving || !selectedRole || readOnly}>
            {saving ? t('admin.identity.saving') : t('admin.identity.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
