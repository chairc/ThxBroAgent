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
import { Loader2, Plus, Search, ShieldCheck, Trash2 } from 'lucide-react'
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
  AdminOrganization,
  AdminPermissionListData,
  AdminRole,
  CreateRoleParams,
  UpdateRoleParams,
} from '@/lib/api/types'
import { deferTask } from '@/lib/ui/defer'
import { playContentEnter } from '@/lib/ui/motion-transition'
import { cn } from '@/lib/utils'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { useRefresh } from '@/hooks/use-refresh'
import { permissionCategoryKey } from './permission-category'
import { permissionText } from './permission-label'
import { filterRolePermissionCatalog, filterRolePermissionCodes } from './role-permission-scope'
import { roleDisplayDescription, roleDisplayName } from './role-label'

const ROLE_KEY_PATTERN = /^[a-z][a-z0-9-]{1,63}$/

/** 渲染权限分类文案 */
function renderCategoryLabel(
  translate: (key: MessageKey) => string,
  category: string,
): string {
  const key = permissionCategoryKey(category)
  return key ? translate(key) : category
}

/**
 * 角色管理分区
 *
 * - 平台模式：管理平台级角色（内置三角色 + 自定义），写操作需 `admin.roles.write`。
 * - 组织模式：管理当前组织角色（内置四角色 + 自定义），需 `org.role.manage`。
 */
export function UserRolePanel({ orgId }: { orgId?: string | null }) {
  const { t } = useI18n()
  const { can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  /** 右侧详情容器: 切换角色时播放入场过渡 */
  const contentRef = useRef<HTMLDivElement>(null)
  /** 上一次选中的角色: 首次自动选中不播放 */
  const previousSelectedIdRef = useRef('')
  const [organizations, setOrganizations] = useState<AdminOrganization[]>([])
  const [selectedOrgId, setSelectedOrgId] = useState('')
  const [roles, setRoles] = useState<AdminRole[]>([])
  const [catalog, setCatalog] = useState<AdminPermissionListData | null>(null)
  const [loading, setLoading] = useState(true)
  const [selectedId, setSelectedId] = useState('')
  const [draftName, setDraftName] = useState('')
  const [draftDescription, setDraftDescription] = useState('')
  const [draftCodes, setDraftCodes] = useState<string[]>([])
  const [saving, setSaving] = useState(false)
  const [createOpen, setCreateOpen] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<AdminRole | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [query, setQuery] = useState('')
  /** 平台模式下的作用域切换；组织模式固定 organization */
  const [roleScope, setRoleScope] = useState<'organization' | 'platform'>(
    orgId ? 'organization' : 'platform',
  )
  const draftBaselineRef = useRef({ name: '', description: '' })
  const draftCodesBaselineRef = useRef<string[]>([])

  const scopedOrgId = orgId ?? (roleScope === 'organization' ? selectedOrgId : null)
  const selectedRole = useMemo(
    () => roles.find((role) => role.role_id === selectedId) ?? null,
    [roles, selectedId],
  )

  const filteredRoles = useMemo(() => {
    const keyword = query.trim().toLowerCase()
    if (!keyword) return roles
    return roles.filter((role) => (
      role.name.toLowerCase().includes(keyword)
      || role.key.toLowerCase().includes(keyword)
      || roleDisplayName(t, role).toLowerCase().includes(keyword)
    ))
  }, [roles, query, t])

  /** 角色列表读取：平台按 admin.roles.read，组织按 org.read */
  const canRead = orgId ? can('org.read', orgId) : can('admin.roles.read')
  /** 权限目录读取：平台角色 admin.permissions.read；平台视图的组织角色 admin.permissions.org.read；组织模式 org.read */
  const canReadCatalog = orgId
    ? can('org.read', orgId)
    : roleScope === 'platform'
      ? can('admin.permissions.read')
      : can('admin.permissions.org.read')

  // 角色切换动效: 已选中角色之间切换时播放, 首次自动选中不播放
  useEffect(() => {
    const previous = previousSelectedIdRef.current
    previousSelectedIdRef.current = selectedId
    if (!previous || previous === selectedId) return
    if (!motionEnabled) return
    playContentEnter(contentRef.current)
  }, [selectedId, motionEnabled])

  /** 当前角色是否可写（超管的 `can()` 恒真） */
  const canWrite = useMemo(() => {
    if (!selectedRole) return false
    if (selectedRole.scope === 'platform') return can('admin.roles.write')
    return Boolean(scopedOrgId) && can('org.role.manage', scopedOrgId ?? undefined)
  }, [selectedRole, can, scopedOrgId])

  /** 超级管理员平台角色：恒为全部权限 */
  const isSuperAdminRole = selectedRole?.scope === 'platform' && selectedRole.key === 'super_admin'
  /** 组织内置角色：名称只读、权限可配置 */
  const isBuiltinOrgRole = selectedRole?.scope === 'organization' && selectedRole.is_system
  const nameReadOnly = !canWrite || Boolean(
    selectedRole?.is_system
    && (selectedRole.scope !== 'platform' || selectedRole.key === 'super_admin'),
  )
  const codesReadOnly = !canWrite || !canReadCatalog || isSuperAdminRole
  const selectedRoleScope = selectedRole?.scope === 'organization' ? 'organization' : 'platform'
  /** 当前角色作用域下可显示的权限目录（平台角色不显示组织面码，反之亦然） */
  const displayCatalog = useMemo(
    () => filterRolePermissionCatalog(catalog, selectedRoleScope),
    [catalog, selectedRoleScope],
  )
  /** 新建角色弹窗使用当前作用域对应的权限目录 */
  const createCategories = useMemo(
    () => filterRolePermissionCatalog(catalog, roleScope)?.categories ?? {},
    [catalog, roleScope],
  )
  const checkedCodes = useMemo(
    () => (isSuperAdminRole
      ? (displayCatalog?.permissions ?? []).map((item) => item.code)
      : draftCodes),
    [isSuperAdminRole, displayCatalog, draftCodes],
  )

  /* -------------------- 数据加载 -------------------- */

  const loadCatalog = useCallback(async () => {
    if (!canRead || !canReadCatalog) {
      setCatalog(null)
      return
    }
    try {
      const data = orgId
        ? await adminApi.listOrganizationPermissions(orgId)
        : roleScope === 'platform'
          ? await adminApi.listPermissions()
          : await adminApi.listOrganizationRolePermissions()
      setCatalog(data)
    } catch {
      setCatalog(null)
    }
  }, [canRead, canReadCatalog, orgId, roleScope])

  const loadRoles = useCallback(async () => {
    if (!canRead) {
      setRoles([])
      setLoading(false)
      return
    }
    setLoading(true)
    try {
      let data
      if (roleScope === 'platform') {
        data = await adminApi.listRoles(null, 'platform')
      } else if (scopedOrgId) {
        data = orgId
          ? await adminApi.listOrganizationRoles(orgId)
          : await adminApi.listRoles(scopedOrgId)
      } else {
        data = { roles: [] }
      }
      setRoles(data.roles)
      setSelectedId((current) => (
        data.roles.some((role) => role.role_id === current)
          ? current
          : (data.roles[0]?.role_id ?? '')
      ))
    } catch {
      setRoles([])
      toast.error(t('admin.identity.roles.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [canRead, roleScope, scopedOrgId, orgId, t])

  useEffect(() => {
    if (!canRead) return
    deferTask(async () => {
      if (!orgId) {
        try {
          const data = await adminApi.listOrganizations({ page: 1, page_size: 100 })
          setOrganizations(data.organizations)
          setSelectedOrgId((current) => current || data.organizations[0]?.org_id || '')
        } catch {
          setOrganizations([])
        }
      }
    })
  }, [canRead, orgId])

  useEffect(() => {
    deferTask(() => loadCatalog())
  }, [loadCatalog])

  useEffect(() => {
    if (roleScope === 'organization' && !scopedOrgId) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 作用域为空时同步清空列表
      setRoles([])
      setLoading(false)
      return
    }
    deferTask(() => loadRoles())
  }, [loadRoles, roleScope, scopedOrgId])

  const { refreshing, refresh } = useRefresh(loadRoles)

  useEffect(() => {
    if (!selectedRole) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 选中项变化时同步编辑草稿
      setDraftName('')
      setDraftDescription('')
      setDraftCodes([])
      draftBaselineRef.current = { name: '', description: '' }
      draftCodesBaselineRef.current = []
      return
    }
    const name = roleDisplayName(t, selectedRole)
    const description = roleDisplayDescription(t, selectedRole)
    const visibleCodes = filterRolePermissionCodes(
      selectedRole.permission_codes,
      selectedRole.scope === 'organization' ? 'organization' : 'platform',
    )
    setDraftName(name)
    setDraftDescription(description)
    setDraftCodes(visibleCodes)
    draftBaselineRef.current = { name, description }
    draftCodesBaselineRef.current = visibleCodes
  }, [selectedRole, t])

  /* -------------------- 操作 -------------------- */

  const toggleCode = (code: string) => {
    if (codesReadOnly) return
    setDraftCodes((current) => (
      current.includes(code)
        ? current.filter((item) => item !== code)
        : [...current, code]
    ))
  }

  const save = async () => {
    if (!selectedRole || !canWrite) return
    const payload: UpdateRoleParams = {}
    if (!nameReadOnly) {
      const name = draftName.trim()
      const description = draftDescription.trim()
      if (name !== draftBaselineRef.current.name) payload.name = name
      if (description !== draftBaselineRef.current.description) payload.description = description
    }
    if (!codesReadOnly) {
      const baseline = draftCodesBaselineRef.current
      const changed = draftCodes.length !== baseline.length
        || draftCodes.some((code) => !baseline.includes(code))
      if (changed) payload.permission_codes = draftCodes
    }
    if (Object.keys(payload).length === 0) return
    setSaving(true)
    try {
      if (selectedRole.scope === 'organization' && scopedOrgId) {
        await adminApi.updateOrganizationRole(scopedOrgId, selectedRole.role_id, payload)
      } else {
        await adminApi.updateRole(selectedRole.role_id, payload)
      }
      toast.success(t('admin.identity.roles.saveSuccess'))
      await loadRoles()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.roles.saveFailed'))
    } finally {
      setSaving(false)
    }
  }

  const removeRole = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      if (deleteTarget.scope === 'organization' && scopedOrgId) {
        await adminApi.deleteOrganizationRole(scopedOrgId, deleteTarget.role_id)
      } else {
        await adminApi.deleteRole(deleteTarget.role_id)
      }
      toast.success(t('admin.identity.roles.deleteSuccess'))
      setSelectedId('')
      await loadRoles()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.roles.deleteFailed'))
    } finally {
      setDeleting(false)
      setDeleteTarget(null)
    }
  }

  const createRole = async (params: CreateRoleParams) => {
    if (params.org_id) {
      return adminApi.createOrganizationRole(params.org_id, params)
    }
    return adminApi.createRole(params)
  }

  const categories = displayCatalog?.categories ?? {}
  const canCreate = roleScope === 'platform'
    ? can('admin.roles.write') && canReadCatalog
    : Boolean(scopedOrgId) && can('org.role.manage', scopedOrgId ?? undefined)
  const canDelete = Boolean(selectedRole && canWrite && !selectedRole.is_system)

  if (!canRead) {
    return (
      <div className="flex h-full min-h-0 flex-col gap-3">
        <p className="py-10 text-center text-sm text-muted-foreground">
          {t('admin.identity.roles.noReadPermission')}
        </p>
      </div>
    )
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        {!orgId && (
          <Select value={roleScope} onValueChange={(value) => setRoleScope(value as typeof roleScope)}>
            <SelectTrigger className="w-36">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="platform">{t('admin.identity.roles.scopePlatform')}</SelectItem>
              <SelectItem value="organization">{t('admin.identity.roles.scopeOrganizationOnly')}</SelectItem>
            </SelectContent>
          </Select>
        )}
        {!orgId && roleScope === 'organization' && (
          <Select value={selectedOrgId} onValueChange={setSelectedOrgId}>
            <SelectTrigger className="w-52">
              <SelectValue placeholder={t('admin.identity.roles.selectOrganization')} />
            </SelectTrigger>
            <SelectContent>
              {organizations.map((org) => (
                <SelectItem key={org.org_id} value={org.org_id}>{org.name}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        {canCreate && (
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            <Plus className="mr-1 h-4 w-4" />
            {t('admin.identity.roles.create')}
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
        {canDelete && (
          <Button
            variant="ghost"
            size="sm"
            className="text-destructive hover:text-destructive"
            onClick={() => setDeleteTarget(selectedRole)}
          >
            <Trash2 className="h-4 w-4" />
            {t('admin.identity.delete')}
          </Button>
        )}
      </div>

      <RefreshableContent
        refreshing={refreshing && roles.length > 0}
        className="flex min-h-0 flex-1 flex-col"
        contentClassName="flex min-h-0 flex-1 flex-col"
      >
        <div className="flex min-h-0 flex-1 flex-col gap-4 md:flex-row">
          <div className="flex max-h-[45%] w-full shrink-0 flex-col gap-2 md:max-h-none md:w-64">
            <div className="relative">
              <Search className="absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                className="pl-8"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder={t('admin.identity.roles.searchPlaceholder')}
              />
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto rounded-lg border">
              {loading ? (
                <div className="flex items-center gap-2 p-3 text-sm text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
                  {t('admin.identity.loading')}
                </div>
              ) : filteredRoles.length === 0 ? (
                <p className="p-3 text-sm text-muted-foreground">{t('admin.identity.roles.empty')}</p>
              ) : (
                <ul className={cn('divide-y', motionEnabled && 'motion-fade-up')}>
                  {filteredRoles.map((role, index) => (
                    <li
                      key={role.role_id}
                      className={cn('flex items-start gap-2 px-2 py-1', motionEnabled && 'motion-list-item')}
                      style={
                        motionEnabled
                          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                          : undefined
                      }
                    >
                      <button
                        type="button"
                        onClick={() => setSelectedId(role.role_id)}
                        className={cn(
                          'flex min-w-0 flex-1 flex-col gap-1 rounded px-1.5 py-1 text-left transition-colors cursor-pointer',
                          role.role_id === selectedId ? 'bg-primary/10' : 'hover:bg-muted/60',
                        )}
                      >
                        <span className="flex items-center gap-1.5 text-sm">
                          <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-muted-foreground" aria-hidden />
                          <span className="truncate">{roleDisplayName(t, role)}</span>
                          {role.is_system && (
                            <Badge variant="outline" className="ml-auto shrink-0">
                              {t('admin.identity.roles.systemBadge')}
                            </Badge>
                          )}
                        </span>
                        <span className="truncate text-xs text-muted-foreground">
                          {role.key} · {t('admin.identity.roles.permissionCount', { count: role.permission_codes.length })}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          <div ref={contentRef} className="min-w-0 flex-1 overflow-y-auto rounded-lg border p-4">
            {!selectedRole ? (
              <p className="text-sm text-muted-foreground">{t('admin.identity.roles.empty')}</p>
            ) : (
              <div className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="role-name">{t('admin.identity.roles.name')}</Label>
                    <Input
                      id="role-name"
                      value={draftName}
                      disabled={nameReadOnly}
                      onChange={(event) => setDraftName(event.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="role-desc">{t('admin.identity.roles.descriptionField')}</Label>
                    <Input
                      id="role-desc"
                      value={draftDescription}
                      disabled={nameReadOnly}
                      onChange={(event) => setDraftDescription(event.target.value)}
                    />
                  </div>
                </div>

                {!canWrite ? (
                  <p className="text-xs text-muted-foreground">
                    {t('admin.identity.roles.readonlyHint')}
                  </p>
                ) : isSuperAdminRole ? (
                  <p className="text-xs text-muted-foreground">
                    {t('admin.identity.roles.superAdminAllPermissions')}
                  </p>
                ) : isBuiltinOrgRole ? (
                  <p className="text-xs text-muted-foreground">
                    {t('admin.identity.roles.systemNameReadonlyHint')}
                  </p>
                ) : null}

                <div className="space-y-2">
                  <p className="text-sm font-medium">{t('admin.identity.roles.permissions')}</p>
                  {!canReadCatalog ? (
                    <p className="text-xs text-muted-foreground">
                      {t('admin.identity.roles.catalogNoPermission')}
                    </p>
                  ) : Object.entries(categories).map(([category, items]) => (
                    <div key={category} className="rounded-md border p-3">
                      <p className="mb-2 text-xs font-medium text-muted-foreground">
                        {renderCategoryLabel(t, category)}
                      </p>
                      <div className={cn('grid gap-1.5 sm:grid-cols-2', motionEnabled && 'motion-fade-up')}>
                        {items.map((permission, index) => (
                          <label
                            key={permission.code}
                            className={cn(
                              'flex items-start gap-2 text-xs',
                              codesReadOnly ? 'cursor-not-allowed opacity-80' : 'cursor-pointer',
                              motionEnabled && 'motion-list-item',
                            )}
                            style={
                              motionEnabled
                                ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                                : undefined
                            }
                          >
                            <input
                              type="checkbox"
                              className="mt-0.5 accent-primary"
                              checked={checkedCodes.includes(permission.code)}
                              disabled={codesReadOnly}
                              onChange={() => toggleCode(permission.code)}
                            />
                            <span className="min-w-0">
                              <span className="block truncate font-mono">{permission.code}</span>
                              <span className="block truncate text-muted-foreground">
                                {permissionText(t, permission).name}
                              </span>
                            </span>
                          </label>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>

                {canWrite && canReadCatalog && (
                  <div className="flex justify-end">
                    <Button size="sm" onClick={() => void save()} disabled={saving || (!nameReadOnly && !draftName.trim())}>
                      {saving ? t('admin.identity.saving') : t('admin.identity.save')}
                    </Button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </RefreshableContent>

      <CreateRoleDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        orgId={roleScope === 'organization' ? scopedOrgId : null}
        categories={createCategories}
        onCreated={() => void loadRoles()}
        createRole={createRole}
      />

      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title={t('admin.identity.roles.deleteConfirmTitle')}
        description={t('admin.identity.roles.deleteConfirmDescription', {
          name: deleteTarget ? roleDisplayName(t, deleteTarget) : '',
        })}
        loading={deleting}
        onConfirm={() => void removeRole()}
      />
    </div>
  )
}

/** 新建角色弹窗（平台或组织） */
function CreateRoleDialog({
  open,
  onOpenChange,
  orgId,
  categories,
  onCreated,
  createRole,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  orgId: string | null
  categories: AdminPermissionListData['categories']
  onCreated: () => void
  createRole: (params: CreateRoleParams) => Promise<AdminRole>
}) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [key, setKey] = useState('')
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [codes, setCodes] = useState<string[]>([])
  const [submitting, setSubmitting] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})

  const submit = async () => {
    const next: Record<string, string> = {}
    const normalizedKey = key.trim().toLowerCase()
    if (!normalizedKey) next.key = t('admin.identity.org.importMissing', { field: t('admin.identity.roles.key') })
    else if (!ROLE_KEY_PATTERN.test(normalizedKey)) next.key = t('admin.identity.roles.importInvalidKey')
    if (!name.trim()) next.name = t('admin.identity.org.importMissing', { field: t('admin.identity.roles.name') })
    setErrors(next)
    if (Object.keys(next).length > 0) return
    setSubmitting(true)
    try {
      await createRole({
        org_id: orgId,
        key: normalizedKey,
        name: name.trim(),
        description: description.trim() || undefined,
        permission_codes: codes,
      })
      toast.success(t('admin.identity.roles.createSuccess'))
      onOpenChange(false)
      setKey('')
      setName('')
      setDescription('')
      setCodes([])
      setErrors({})
      onCreated()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.roles.createFailed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>{t('admin.identity.roles.createTitle')}</DialogTitle>
          <DialogDescription>{t('admin.identity.roles.description')}</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="role-key">{t('admin.identity.roles.key')}</Label>
              <Input
                id="role-key"
                value={key}
                aria-invalid={Boolean(errors.key)}
                onChange={(event) => setKey(event.target.value)}
              />
              {errors.key && <p className="text-xs text-destructive">{errors.key}</p>}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="role-new-name">{t('admin.identity.roles.name')}</Label>
              <Input
                id="role-new-name"
                value={name}
                aria-invalid={Boolean(errors.name)}
                onChange={(event) => setName(event.target.value)}
              />
              {errors.name && <p className="text-xs text-destructive">{errors.name}</p>}
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="role-new-desc">{t('admin.identity.roles.descriptionField')}</Label>
            <Input id="role-new-desc" value={description} onChange={(event) => setDescription(event.target.value)} />
          </div>
          <div className={cn('max-h-[220px] space-y-2 overflow-y-auto', motionEnabled && 'motion-fade-up')}>
            {Object.entries(categories).map(([category, items]) => (
              <div key={category} className="rounded-md border p-2">
                <p className="mb-1 text-xs font-medium text-muted-foreground">
                  {renderCategoryLabel(t, category)}
                </p>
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
                      onChange={() => setCodes((current) => (
                        current.includes(permission.code)
                          ? current.filter((item) => item !== permission.code)
                          : [...current, permission.code]
                      ))}
                    />
                    <span className="font-mono">{permission.code}</span>
                  </label>
                ))}
              </div>
            ))}
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('admin.identity.cancel')}
          </Button>
          <Button onClick={() => void submit()} disabled={submitting || !key.trim() || !name.trim()}>
            {submitting ? t('admin.identity.saving') : t('admin.identity.roles.create')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
