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

import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import { Archive, ArchiveRestore, Download, Loader2, Pencil, Search, Trash2, Upload, UserPlus } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { DataPagination } from '@/components/ui/data-pagination'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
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
import { useAuth } from '@/providers/auth-provider'
import { adminApi } from '@/lib/api'
import type { AdminOrganization, AdminRole, AdminUser, PaginationMeta } from '@/lib/api/types'
import { runSequential } from '@/lib/utils/batch'
import { downloadCsv, serializeCsv } from '@/lib/identity/csv'
import { useRowSelection } from '@/hooks/use-row-selection'
import { useRefresh } from '@/hooks/use-refresh'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { deferTask } from '@/lib/ui/defer'
import { cn } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'
import { BatchActionBar } from './batch-action-bar'
import { CsvImportDialog } from './csv-import-dialog'
import { platformIdentityName, roleDisplayName } from './role-label'
import { UserPicker } from './user-picker'

const DEFAULT_PAGE_SIZE = 20
const SLUG_PATTERN = /^[a-z0-9][a-z0-9-]{1,63}$/

/** 计划名称展示（内置计划名称本地化，自定义名称原样展示） */
function displayPlanName(planName: string, t: (key: MessageKey) => string): string {
  const key = planNameKey(planName)
  return key ? t(key) : planName
}

/** 组织订阅计划展示：优先显示计划名称，缺失时回退标识或「无订阅」 */
function organizationPlanLabel(
  planKey: string | null | undefined,
  planName: string | null | undefined,
  t: (key: MessageKey) => string,
): string {
  if (!planKey) return t('admin.identity.org.planNone')
  return planName ? displayPlanName(planName, t) : planKey
}

/** 组织管理分区：平台超管全量管理；平台管理员持页面码只读查看；组织 owner/admin 只管理当前组织 */
export function UserOrganizationPanel({ orgId }: { orgId?: string | null }) {
  const { isSuperAdmin } = useAuth()
  if (orgId) return <OrganizationSelfService orgId={orgId} />
  return <PlatformOrganizationPanel readOnly={!isSuperAdmin} />
}

/** 平台侧组织列表（超级管理员全量管理；平台管理员只读查看） */
function PlatformOrganizationPanel({ readOnly }: { readOnly: boolean }) {
  const { t } = useI18n()
  const { can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const canRead = can('admin.organizations.read')
  const features = useUiFeatures()
  const selection = useRowSelection()
  const [organizations, setOrganizations] = useState<AdminOrganization[]>([])
  const [pagination, setPagination] = useState<PaginationMeta | null>(null)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<'all' | 'active' | 'archived'>('all')
  const [createOpen, setCreateOpen] = useState(false)
  const [importOpen, setImportOpen] = useState(false)
  const [membersTarget, setMembersTarget] = useState<AdminOrganization | null>(null)
  const [editTarget, setEditTarget] = useState<AdminOrganization | null>(null)
  const [archiveTarget, setArchiveTarget] = useState<AdminOrganization | null>(null)
  const [archiving, setArchiving] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<AdminOrganization | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [batchArchiveOpen, setBatchArchiveOpen] = useState(false)
  const [batchArchiving, setBatchArchiving] = useState(false)
  /** 导入会话内的 slug 去重集合（打开导入弹窗时重置） */
  const importSlugRef = useRef<Set<string>>(new Set())

  const load = useCallback(async (targetPage: number) => {
    if (!canRead) {
      setLoading(false)
      return
    }
    setLoading(true)
    setFailed(false)
    try {
      const data = await adminApi.listOrganizations({
        page: targetPage,
        page_size: pageSize,
        search: search || undefined,
        status: status === 'all' ? undefined : status,
      })
      setOrganizations(data.organizations)
      setPagination(data.pagination)
    } catch {
      setFailed(true)
      setOrganizations([])
      setPagination(null)
    } finally {
      setLoading(false)
    }
  }, [canRead, search, status, pageSize])

  useEffect(() => {
    const timer = setTimeout(() => setSearch(searchInput.trim()), 300)
    return () => clearTimeout(timer)
  }, [searchInput])

  useEffect(() => {
    if (!canRead) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 筛选变化时回到第一页并清空选择
    setPage(1)
    selection.clear()
    deferTask(() => load(1))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- 筛选变化时回到第一页并清空选择
  }, [canRead, search, status, pageSize])

  /** 通用刷新：动效开启时展示毛玻璃遮罩与最短展示时长 */
  const refreshAction = useCallback(() => load(page), [load, page])
  const { refreshing, refresh } = useRefresh(refreshAction)

  const changePage = (next: number) => {
    const totalPages = pagination?.total_pages ?? 1
    if (next < 1 || next > totalPages || loading) return
    setPage(next)
    selection.clear()
    void load(next)
  }

  const toggleArchive = async () => {
    if (!archiveTarget) return
    setArchiving(true)
    try {
      await adminApi.updateOrganization(archiveTarget.org_id, {
        status: archiveTarget.status === 'active' ? 'archived' : 'active',
      })
      await load(page)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.loadFailed'))
    } finally {
      setArchiving(false)
      setArchiveTarget(null)
    }
  }

  /** 删除组织：级联清理成员/组织角色/授权与订阅，不可恢复 */
  const deleteOrg = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await adminApi.deleteOrganization(deleteTarget.org_id)
      toast.success(t('admin.identity.org.deleteSuccess'))
      selection.clear()
      await load(page)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.org.deleteFailed'))
    } finally {
      setDeleting(false)
      setDeleteTarget(null)
    }
  }

  const batchArchive = async () => {
    const targets = organizations.filter(
      (org) => selection.selected.has(org.org_id) && org.status === 'active',
    )
    if (targets.length === 0) {
      toast.error(t('admin.identity.org.batchNoActive'))
      setBatchArchiveOpen(false)
      return
    }
    setBatchArchiving(true)
    const result = await runSequential(targets, (org) => (
      adminApi.updateOrganization(org.org_id, { status: 'archived' })
    ))
    setBatchArchiving(false)
    setBatchArchiveOpen(false)
    selection.clear()
    await load(page)
    if (result.failed.length === 0) {
      toast.success(t('admin.identity.org.batchArchiveDone', { ok: result.succeeded.length }))
    } else {
      toast.error(t('admin.identity.org.batchArchivePartial', {
        ok: result.succeeded.length,
        failed: result.failed.length,
      }))
    }
  }

  const exportCurrentPage = () => {
    if (organizations.length === 0) {
      toast.error(t('admin.identity.export.empty'))
      return
    }
    downloadCsv(
      `organizations-page-${page}.csv`,
      serializeCsv([
        [
          t('admin.identity.org.slug'),
          t('admin.identity.org.name'),
          t('admin.identity.org.descriptionField'),
          t('admin.identity.org.owner'),
          t('admin.identity.org.planLabel'),
          t('admin.identity.org.csvStatus'),
          t('admin.identity.org.csvMemberCount'),
          t('admin.identity.org.createdAt'),
        ],
        ...organizations.map((org) => [
          org.slug,
          org.name,
          org.description,
          org.owner_username || org.owner_user_id,
          org.plan_name ?? org.plan_key ?? '',
          org.status,
          org.member_count,
          org.created_at ?? '',
        ]),
      ]),
    )
    toast.success(t('admin.identity.export.done', { count: organizations.length }))
  }

  const pageOrganizationIds = organizations.map((org) => org.org_id)
  const allSelected = pageOrganizationIds.length > 0
    && pageOrganizationIds.every((id) => selection.selected.has(id))

  if (!canRead) {
    return (
      <div className="flex h-full min-h-0 flex-col gap-3">
        <p className="py-10 text-center text-sm text-muted-foreground">
          {t('admin.identity.org.noReadPermission')}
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
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder={t('admin.identity.org.searchPlaceholder')}
          />
        </div>
        <Select value={status} onValueChange={(value) => setStatus(value as typeof status)}>
          <SelectTrigger className="w-32">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">{t('admin.identity.org.statusAll')}</SelectItem>
            <SelectItem value="active">{t('admin.identity.org.statusActive')}</SelectItem>
            <SelectItem value="archived">{t('admin.identity.org.statusArchived')}</SelectItem>
          </SelectContent>
        </Select>
        {readOnly ? null : (
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            {t('admin.identity.org.create')}
          </Button>
        )}
        {readOnly ? null : (
          <Button variant="outline" size="sm" onClick={() => {
            importSlugRef.current = new Set()
            setImportOpen(true)
          }}>
            <Upload className="mr-1 h-4 w-4" />
            {t('admin.identity.import')}
          </Button>
        )}
        <Button
          variant="outline"
          size="sm"
          onClick={exportCurrentPage}
          title={t('admin.identity.export.currentPage')}
          aria-label={t('admin.identity.export.currentPage')}
        >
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
      </div>

      {readOnly ? null : (
        <BatchActionBar count={selection.count} onClear={selection.clear}>
          <Button size="sm" variant="outline" onClick={() => setBatchArchiveOpen(true)}>
            <Archive className="mr-1 h-4 w-4" />
            {t('admin.identity.org.batchArchive')}
          </Button>
        </BatchActionBar>
      )}

      <RefreshableContent
        refreshing={refreshing && organizations.length > 0}
        className="flex min-h-0 flex-1 flex-col"
        contentClassName="flex min-h-0 flex-1 flex-col"
      >
      {loading ? (
        <div className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
          {t('admin.identity.loading')}
        </div>
      ) : failed ? (
        <p className="py-10 text-sm text-muted-foreground">{t('admin.identity.org.loadFailed')}</p>
      ) : organizations.length === 0 ? (
        <p className={cn('py-10 text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('admin.identity.org.empty')}</p>
      ) : (
        <div className="min-h-0 flex-1 overflow-y-auto pr-1">
          <div className="mb-1 flex items-center gap-2 px-1">
            {readOnly ? null : (
              <input
                type="checkbox"
                className="accent-primary"
                aria-label={t('admin.identity.batch.selectAll')}
                checked={allSelected}
                onChange={(event) => selection.toggleAll(pageOrganizationIds, event.target.checked)}
              />
            )}
            <span className="text-xs text-muted-foreground">
              {t('admin.identity.batch.selected', { count: selection.count })}
            </span>
          </div>
          <div className={cn('space-y-2', motionEnabled && 'motion-fade-up')}>
            {organizations.map((org, index) => (
              <div
                key={org.org_id}
                className={cn(
                  'flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-card px-3 py-3 transition-colors hover:border-primary/40',
                  motionEnabled && 'motion-list-item',
                )}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                    : undefined
                }
              >
                <div className="flex min-w-0 items-start gap-2.5">
                  {readOnly ? null : (
                    <input
                      type="checkbox"
                      className="mt-1 accent-primary"
                      aria-label={t('admin.identity.batch.selectRow', { name: org.name })}
                      checked={selection.isSelected(org.org_id)}
                      onChange={() => selection.toggle(org.org_id)}
                    />
                  )}
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate text-sm font-medium">{org.name}</span>
                      <Badge variant={org.status === 'active' ? 'secondary' : 'outline'}>
                        {org.status === 'active'
                          ? t('admin.identity.org.statusActive')
                          : t('admin.identity.org.statusArchived')}
                      </Badge>
                      {features.subscription_plan && (
                        <Badge variant="outline">
                          {t('admin.identity.org.planLabel')}: {organizationPlanLabel(org.plan_key, org.plan_name, t)}
                        </Badge>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {org.slug} · {t('admin.identity.org.memberCount', { count: org.member_count })}
                      {org.owner_username ? ` · ${org.owner_username}` : ''}
                      {org.created_at ? ` · ${new Date(org.created_at).toLocaleDateString()}` : ''}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-1">
                  <Button variant="ghost" size="sm" onClick={() => setMembersTarget(org)}>
                    {t('admin.identity.org.manageMembers')}
                  </Button>
                  {readOnly ? null : (
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-8 w-8"
                      aria-label={t('admin.identity.org.editTitle')}
                      title={t('admin.identity.org.editTitle')}
                      onClick={() => setEditTarget(org)}
                    >
                      <Pencil className="h-4 w-4" />
                    </Button>
                  )}
                  {readOnly ? null : (
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-8 w-8"
                      aria-label={org.status === 'active'
                        ? t('admin.identity.org.statusArchived')
                        : t('admin.identity.org.statusActive')}
                      title={org.status === 'active'
                        ? t('admin.identity.org.statusArchived')
                        : t('admin.identity.org.statusActive')}
                      onClick={() => setArchiveTarget(org)}
                    >
                      {org.status === 'active'
                        ? <Archive className="h-4 w-4" />
                        : <ArchiveRestore className="h-4 w-4" />}
                    </Button>
                  )}
                  {readOnly ? null : (
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-8 w-8 text-destructive hover:text-destructive"
                      aria-label={t('admin.identity.org.deleteConfirmTitle')}
                      title={t('admin.identity.org.deleteConfirmTitle')}
                      onClick={() => setDeleteTarget(org)}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
      </RefreshableContent>

      <DataPagination
        page={page}
        pageSize={pageSize}
        total={pagination?.total ?? 0}
        loading={loading}
        className="shrink-0"
        onPageChange={changePage}
        onPageSizeChange={setPageSize}
      />

      <CreateOrganizationDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        onCreated={() => void load(page)}
      />

      <CsvImportDialog<{ slug: string; name: string; description: string; owner: string; planKey: string }>
        open={importOpen}
        onOpenChange={setImportOpen}
        title={t('admin.identity.org.importTitle')}
        description={t('admin.identity.org.importDescription')}
        headers={[
          t('admin.identity.org.slug'),
          t('admin.identity.org.name'),
          t('admin.identity.org.descriptionField'),
          t('admin.identity.org.owner'),
          t('admin.identity.org.planLabel'),
        ]}
        templateName="organizations-template.csv"
        parseRow={(record) => {
          const slug = (record[t('admin.identity.org.slug')] || record.slug || '').trim().toLowerCase()
          const name = (record[t('admin.identity.org.name')] || record.name || '').trim()
          const owner = (record[t('admin.identity.org.owner')] || record.owner_user_id || '').trim()
          if (!slug) return { ok: false, reason: t('admin.identity.org.importMissing', { field: t('admin.identity.org.slug') }) }
          if (!SLUG_PATTERN.test(slug)) return { ok: false, reason: t('admin.identity.org.importInvalidSlug') }
          if (importSlugRef.current.has(slug)) return { ok: false, reason: t('admin.identity.org.importDuplicateSlug') }
          if (!name) return { ok: false, reason: t('admin.identity.org.importMissing', { field: t('admin.identity.org.name') }) }
          if (!owner) return { ok: false, reason: t('admin.identity.org.importMissing', { field: t('admin.identity.org.owner') }) }
          importSlugRef.current.add(slug)
          return {
            ok: true,
            value: {
              slug,
              name,
              description: (record[t('admin.identity.org.descriptionField')] || record.description || '').trim(),
              owner,
              planKey: (record[t('admin.identity.org.planLabel')] || record.plan_key || '').trim(),
            },
          }
        }}
        execute={(value) => adminApi.createOrganization({
          slug: value.slug,
          name: value.name,
          description: value.description || undefined,
          owner_user_id: value.owner,
          plan_key: value.planKey || undefined,
        })}
        onImported={() => void load(page)}
      />

      <OrganizationMembersDialog
        organization={membersTarget}
        readOnly={readOnly}
        ownerUserId={membersTarget?.owner_user_id ?? null}
        canTransferOwner={!readOnly}
        onClose={() => setMembersTarget(null)}
        onChanged={() => void load(page)}
      />

      <EditOrganizationDialog
        organization={editTarget}
        onClose={() => setEditTarget(null)}
        onSaved={() => void load(page)}
      />

      <ConfirmDialog
        open={archiveTarget !== null}
        onOpenChange={(open) => !open && setArchiveTarget(null)}
        title={archiveTarget?.name}
        description={archiveTarget
          ? (archiveTarget.status === 'active'
            ? t('admin.identity.org.statusArchived')
            : t('admin.identity.org.statusActive'))
          : ''}
        confirmText={archiveTarget
          ? (archiveTarget.status === 'active'
            ? t('admin.identity.org.statusArchived')
            : t('admin.identity.org.statusActive'))
          : undefined}
        destructive={false}
        loading={archiving}
        onConfirm={() => void toggleArchive()}
      />

      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title={t('admin.identity.org.deleteConfirmTitle')}
        description={t('admin.identity.org.deleteConfirmDescription', {
          name: deleteTarget?.name ?? '',
        })}
        confirmText={t('admin.identity.org.delete')}
        destructive
        loading={deleting}
        onConfirm={() => void deleteOrg()}
      />

      <ConfirmDialog
        open={batchArchiveOpen}
        onOpenChange={setBatchArchiveOpen}
        title={t('admin.identity.org.batchArchiveTitle')}
        description={t('admin.identity.org.batchArchiveDescription', { count: selection.count })}
        confirmText={t('admin.identity.org.batchArchive')}
        destructive={false}
        loading={batchArchiving}
        onConfirm={() => void batchArchive()}
      />
    </div>
  )
}

/** 新建组织弹窗（含内联校验） */
function CreateOrganizationDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  onCreated: () => void
}) {
  const { t } = useI18n()
  const features = useUiFeatures()
  const [slug, setSlug] = useState('')
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  /** 属主通过用户选择器回填，只提交 user_id */
  const [ownerUser, setOwnerUser] = useState<AdminUser | null>(null)
  const [planKey, setPlanKey] = useState('')
  const [plans, setPlans] = useState<{ key: string; name: string }[]>([])
  const [submitting, setSubmitting] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})

  useEffect(() => {
    if (!open || !features.subscription_plan) return
    adminApi.listPlans()
      .then((data) => setPlans(data.plans
        .filter((plan) => {
          const scope = plan.scope ?? 'both'
          return plan.status === 'active' && (scope === 'organization' || scope === 'both')
        })
        .map((plan) => ({ key: plan.key, name: plan.name }))))
      .catch(() => setPlans([]))
  }, [open, features.subscription_plan])

  const validate = (): Record<string, string> => {
    const next: Record<string, string> = {}
    const normalizedSlug = slug.trim().toLowerCase()
    if (!normalizedSlug) next.slug = t('admin.identity.org.importMissing', { field: t('admin.identity.org.slug') })
    else if (!SLUG_PATTERN.test(normalizedSlug)) next.slug = t('admin.identity.org.importInvalidSlug')
    if (!name.trim()) next.name = t('admin.identity.org.importMissing', { field: t('admin.identity.org.name') })
    if (!ownerUser) next.owner = t('admin.identity.org.importMissing', { field: t('admin.identity.org.owner') })
    return next
  }

  const submit = async () => {
    const nextErrors = validate()
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0 || !ownerUser) return
    setSubmitting(true)
    try {
      await adminApi.createOrganization({
        slug: slug.trim().toLowerCase(),
        name: name.trim(),
        description: description.trim() || undefined,
        owner_user_id: ownerUser.user_id,
        plan_key: planKey || undefined,
      })
      toast.success(t('admin.identity.org.createSuccess'))
      onOpenChange(false)
      setSlug('')
      setName('')
      setDescription('')
      setOwnerUser(null)
      setPlanKey('')
      setErrors({})
      onCreated()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.org.createFailed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('admin.identity.org.createTitle')}</DialogTitle>
          <DialogDescription>{t('admin.identity.org.createDescription')}</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="org-slug">{t('admin.identity.org.slug')}</Label>
            <Input
              id="org-slug"
              value={slug}
              aria-invalid={Boolean(errors.slug)}
              onChange={(event) => setSlug(event.target.value)}
            />
            <p className="text-xs text-muted-foreground">{t('admin.identity.org.slugHint')}</p>
            {errors.slug && <p className="text-xs text-destructive">{errors.slug}</p>}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="org-name">{t('admin.identity.org.name')}</Label>
            <Input
              id="org-name"
              value={name}
              aria-invalid={Boolean(errors.name)}
              onChange={(event) => setName(event.target.value)}
            />
            {errors.name && <p className="text-xs text-destructive">{errors.name}</p>}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="org-desc">{t('admin.identity.org.descriptionField')}</Label>
            <Input id="org-desc" value={description} onChange={(event) => setDescription(event.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="org-owner">{t('admin.identity.org.owner')}</Label>
            <UserPicker
              id="org-owner"
              value={ownerUser}
              onChange={setOwnerUser}
              role="user"
              placeholder={t('admin.identity.org.ownerPlaceholder')}
            />
            {errors.owner && <p className="text-xs text-destructive">{errors.owner}</p>}
          </div>
          {features.subscription_plan && plans.length > 0 && (
            <div className="space-y-1.5">
              <Label>{t('admin.identity.org.plan')}</Label>
              <Select value={planKey || 'none'} onValueChange={(value) => setPlanKey(value === 'none' ? '' : value)}>
                <SelectTrigger ariaLabel={t('admin.identity.org.plan')}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">{t('admin.identity.org.planNone')}</SelectItem>
                  {plans.map((plan) => (
                    <SelectItem key={plan.key} value={plan.key}>
                      {displayPlanName(plan.name, t)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('admin.identity.cancel')}
          </Button>
          <Button onClick={() => void submit()} disabled={submitting}>
            {submitting ? t('admin.identity.saving') : t('admin.identity.org.create')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/**
 * 编辑组织弹窗：标识、名称、描述与计划
 *
 * 描述类字段走 `PUT /admin/organizations/{org_id}`；计划属订阅语义，变更时
 * 调用组织订阅端点（接口层按平台码 `billing.plan.manage` 判定）。
 */
function EditOrganizationDialog({
  organization,
  onClose,
  onSaved,
}: {
  organization: AdminOrganization | null
  onClose: () => void
  onSaved: () => void
}) {
  const { t } = useI18n()
  const features = useUiFeatures()
  const [slug, setSlug] = useState('')
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [planKey, setPlanKey] = useState('')
  const [plans, setPlans] = useState<{ key: string; name: string }[]>([])
  const [submitting, setSubmitting] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})

  useEffect(() => {
    if (!organization) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 打开弹窗时用当前组织值初始化表单
    setSlug(organization.slug)
    setName(organization.name)
    setDescription(organization.description ?? '')
    setPlanKey(organization.plan_key ?? '')
    setErrors({})
  }, [organization])

  useEffect(() => {
    if (!organization || !features.subscription_plan) return
    adminApi.listPlans()
      .then((data) => setPlans(data.plans
        .filter((plan) => {
          const scope = plan.scope ?? 'both'
          return plan.status === 'active'
            && (scope === 'organization' || scope === 'both')
        })
        .map((plan) => ({ key: plan.key, name: plan.name }))))
      .catch(() => setPlans([]))
  }, [organization, features.subscription_plan])

  const validate = (): Record<string, string> => {
    const next: Record<string, string> = {}
    const normalizedSlug = slug.trim().toLowerCase()
    if (!normalizedSlug) next.slug = t('admin.identity.org.importMissing', { field: t('admin.identity.org.slug') })
    else if (!SLUG_PATTERN.test(normalizedSlug)) next.slug = t('admin.identity.org.importInvalidSlug')
    if (!name.trim()) next.name = t('admin.identity.org.importMissing', { field: t('admin.identity.org.name') })
    return next
  }

  const submit = async () => {
    if (!organization) return
    const nextErrors = validate()
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return
    setSubmitting(true)
    try {
      const normalizedSlug = slug.trim().toLowerCase()
      const normalizedDescription = description.trim()
      const profileChanged = normalizedSlug !== organization.slug
        || name.trim() !== organization.name
        || normalizedDescription !== (organization.description ?? '')
      if (profileChanged) {
        await adminApi.updateOrganization(organization.org_id, {
          slug: normalizedSlug,
          name: name.trim(),
          description: normalizedDescription,
        })
      }
      if (planKey && planKey !== (organization.plan_key ?? '')) {
        await adminApi.assignOrganizationSubscription(organization.org_id, { plan_key: planKey })
      }
      toast.success(t('admin.identity.org.editSuccess'))
      onClose()
      onSaved()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.org.editFailed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={organization !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('admin.identity.org.editTitle')}</DialogTitle>
          <DialogDescription>{t('admin.identity.org.editDescription')}</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="org-edit-slug">{t('admin.identity.org.slug')}</Label>
            <Input
              id="org-edit-slug"
              value={slug}
              aria-invalid={Boolean(errors.slug)}
              onChange={(event) => setSlug(event.target.value)}
            />
            <p className="text-xs text-muted-foreground">{t('admin.identity.org.slugHint')}</p>
            {errors.slug && <p className="text-xs text-destructive">{errors.slug}</p>}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="org-edit-name">{t('admin.identity.org.name')}</Label>
            <Input
              id="org-edit-name"
              value={name}
              aria-invalid={Boolean(errors.name)}
              onChange={(event) => setName(event.target.value)}
            />
            {errors.name && <p className="text-xs text-destructive">{errors.name}</p>}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="org-edit-desc">{t('admin.identity.org.descriptionField')}</Label>
            <Input
              id="org-edit-desc"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </div>
          {features.subscription_plan && (
            <div className="space-y-1.5">
              <Label>{t('admin.identity.org.plan')}</Label>
              <Select
                value={planKey || 'none'}
                onValueChange={(value) => setPlanKey(value === 'none' ? '' : value)}
              >
                <SelectTrigger disabled={plans.length === 0} ariaLabel={t('admin.identity.org.plan')}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">{t('admin.identity.org.planNone')}</SelectItem>
                  {plans.map((plan) => (
                    <SelectItem key={plan.key} value={plan.key}>
                      {displayPlanName(plan.name, t)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t('admin.identity.cancel')}
          </Button>
          <Button onClick={() => void submit()} disabled={submitting}>
            {submitting ? t('admin.identity.saving') : t('admin.identity.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** 组织详情与成员查看/管理弹窗；readOnly 时仅查看成员与角色；canTransferOwner 时超管可转移属主 */
function OrganizationMembersDialog({
  organization,
  readOnly = false,
  ownerUserId = null,
  canTransferOwner = false,
  onClose,
  onChanged,
}: {
  organization: AdminOrganization | null
  readOnly?: boolean
  /** 当前属主用户 ID（用于属主徽标与转移候选过滤） */
  ownerUserId?: string | null
  /** 是否允许转移属主（平台侧超管） */
  canTransferOwner?: boolean
  onClose: () => void
  onChanged: () => void
}) {
  const { t } = useI18n()
  const { isAdmin } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const [members, setMembers] = useState<Awaited<ReturnType<typeof adminApi.listOrganizationMembers>>['members']>([])
  const [roles, setRoles] = useState<AdminRole[]>([])
  const [loading, setLoading] = useState(false)
  /** 添加成员：通过用户选择器搜索并点选，避免直接输入用户 ID */
  const [selectedUser, setSelectedUser] = useState<AdminUser | null>(null)
  const [selectedRoles, setSelectedRoles] = useState<string[]>([])
  const [submitting, setSubmitting] = useState(false)
  const [addError, setAddError] = useState('')
  const [removeTarget, setRemoveTarget] = useState<{ user_id: string; username: string } | null>(null)
  const [removing, setRemoving] = useState(false)
  /** 编辑成员组织角色 */
  const [roleTarget, setRoleTarget] = useState<{ user_id: string; username: string; role_ids: string[] } | null>(null)
  const [editRoleIds, setEditRoleIds] = useState<string[]>([])
  const [savingRoles, setSavingRoles] = useState(false)
  /** 转移属主（仅超管） */
  const [transferTarget, setTransferTarget] = useState<{ user_id: string; username: string } | null>(null)
  const [transferring, setTransferring] = useState(false)

  const load = useCallback(async () => {
    if (!organization) return
    setLoading(true)
    try {
      const [memberData, roleData] = await Promise.all([
        adminApi.listOrganizationUsers(organization.org_id),
        adminApi.listOrganizationRoles(organization.org_id),
      ])
      setMembers(memberData.members)
      setRoles(roleData.roles)
    } catch {
      setMembers([])
      setRoles([])
    } finally {
      setLoading(false)
    }
  }, [organization])

  useEffect(() => {
    if (!organization) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 切换组织时重置成员表单
    setSelectedUser(null)
    setSelectedRoles([])
    setAddError('')
    deferTask(() => load())
  }, [organization, load])

  const addMember = async () => {
    if (!organization) return
    if (!selectedUser) {
      setAddError(t('admin.identity.org.importMissing', { field: t('admin.identity.org.searchUser') }))
      return
    }
    setAddError('')
    setSubmitting(true)
    try {
      await adminApi.addOrganizationUser(organization.org_id, {
        user_id: selectedUser.user_id,
        role_ids: selectedRoles,
      })
      toast.success(t('admin.identity.org.addSuccess'))
      setSelectedUser(null)
      setSelectedRoles([])
      await load()
      onChanged()
    } catch (error) {
      const message = error instanceof Error ? error.message : t('admin.identity.org.addFailed')
      setAddError(message)
      toast.error(message)
    } finally {
      setSubmitting(false)
    }
  }

  const removeMember = async () => {
    if (!organization || !removeTarget) return
    setRemoving(true)
    try {
      await adminApi.removeOrganizationUser(organization.org_id, removeTarget.user_id)
      toast.success(t('admin.identity.org.removeSuccess'))
      await load()
      onChanged()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.org.removeFailed'))
    } finally {
      setRemoving(false)
      setRemoveTarget(null)
    }
  }

  const toggleRole = (roleId: string) => {
    setSelectedRoles((current) => (
      current.includes(roleId)
        ? current.filter((id) => id !== roleId)
        : [...current, roleId]
    ))
  }

  const saveMemberRoles = async () => {
    if (!organization || !roleTarget) return
    setSavingRoles(true)
    try {
      await adminApi.updateOrganizationUser(
        organization.org_id, roleTarget.user_id, editRoleIds,
      )
      toast.success(t('admin.identity.org.rolesUpdated'))
      setRoleTarget(null)
      await load()
      onChanged()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.org.addFailed'))
    } finally {
      setSavingRoles(false)
    }
  }

  /** 转移属主：新属主须为普通用户成员；原属主失去 owner 角色 */
  const transferOwner = async () => {
    if (!organization || !transferTarget) return
    setTransferring(true)
    try {
      await adminApi.updateOrganization(organization.org_id, {
        owner_user_id: transferTarget.user_id,
      })
      toast.success(t('admin.identity.org.transferSuccess'))
      setTransferTarget(null)
      await load()
      onChanged()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.org.transferFailed'))
    } finally {
      setTransferring(false)
    }
  }

  return (
    <>
      <Dialog open={organization !== null} onOpenChange={(open) => !open && onClose()}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>
              {t('admin.identity.org.membersTitle', { name: organization?.name ?? '' })}
            </DialogTitle>
            <DialogDescription>
              {organization
                ? `${organization.slug} · ${t('admin.identity.org.owner')}: ${organization.owner_username || organization.owner_user_id}`
                  + `${organization.created_at ? ` · ${t('admin.identity.org.createdAt')}: ${new Date(organization.created_at).toLocaleDateString()}` : ''}`
                : t('admin.identity.org.detailHint')}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            {readOnly ? null : (
              <div className="rounded-md border p-3">
                <div className="space-y-1">
                  <Label htmlFor="org-member-search">{t('admin.identity.org.searchUser')}</Label>
                  <div className="flex flex-wrap items-center gap-2">
                    <UserPicker
                      id="org-member-search"
                      className="min-w-[240px] flex-1"
                      value={selectedUser}
                      onChange={setSelectedUser}
                      orgId={organization?.org_id}
                      searchMode={isAdmin ? 'fuzzy' : 'exact'}
                    />
                    <Button
                      size="sm"
                      className="h-9"
                      onClick={() => void addMember()}
                      disabled={submitting || !selectedUser}
                    >
                      <UserPlus className="mr-1 h-4 w-4" />
                      {t('admin.identity.org.addMember')}
                    </Button>
                  </div>
                </div>
                {addError && <p className="mt-1 text-xs text-destructive">{addError}</p>}
                <div className="mt-2 flex flex-wrap gap-3">
                  {roles.map((role) => (
                    <label key={role.role_id} className="flex cursor-pointer items-center gap-1.5 text-xs">
                      <input
                        type="checkbox"
                        className="accent-primary"
                        checked={selectedRoles.includes(role.role_id)}
                        onChange={() => toggleRole(role.role_id)}
                      />
                      {roleDisplayName(t, role)}
                    </label>
                  ))}
                </div>
              </div>
            )}

            {loading ? (
              <div className="flex items-center gap-2 py-6 text-sm text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
                {t('admin.identity.loading')}
              </div>
            ) : members.length === 0 ? (
              <p className={cn('py-6 text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('admin.identity.org.membersEmpty')}</p>
            ) : (
              <ul className={cn('max-h-[320px] divide-y overflow-y-auto rounded-md border', motionEnabled && 'motion-fade-up')}>
                {members.map((member, index) => (
                  <li
                    key={member.user_id}
                    className={cn(
                      'flex items-center justify-between gap-3 px-3 py-2',
                      motionEnabled && 'motion-list-item',
                    )}
                    style={
                      motionEnabled
                        ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                        : undefined
                    }
                  >
                    <div className="min-w-0">
                      <p className="flex items-center gap-2 truncate text-sm">
                        <span className="truncate">
                          {member.username}
                          {member.display_name ? ` · ${member.display_name}` : ''}
                        </span>
                        {member.user_id === ownerUserId && (
                          <Badge variant="secondary">{t('admin.identity.org.ownerBadge')}</Badge>
                        )}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {t('admin.identity.org.platformRole')}: {platformIdentityName(t, member.platform_role)}
                        {' · '}
                        {member.roles.length > 0
                          ? member.roles.map((role) => roleDisplayName(t, role)).join(', ')
                          : t('admin.identity.org.rolesEmpty')}
                      </p>
                    </div>
                    <div className="flex items-center gap-1">
                      {canTransferOwner && member.user_id !== ownerUserId
                        && member.platform_role === 'user' && (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setTransferTarget({
                            user_id: member.user_id,
                            username: member.username,
                          })}
                        >
                          {t('admin.identity.org.transferOwner')}
                        </Button>
                      )}
                      {readOnly ? null : (
                        <>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => {
                              setRoleTarget(member)
                              setEditRoleIds(member.role_ids)
                            }}
                          >
                            <Pencil className="mr-1 h-3.5 w-3.5" />
                            {t('admin.identity.org.editRoles')}
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            className="text-destructive hover:text-destructive"
                            onClick={() => setRemoveTarget({ user_id: member.user_id, username: member.username })}
                          >
                            {t('admin.identity.org.remove')}
                          </Button>
                        </>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={removeTarget !== null}
        onOpenChange={(open) => !open && setRemoveTarget(null)}
        title={t('admin.identity.org.removeConfirmTitle')}
        description={t('admin.identity.org.removeConfirmDescription', {
          name: removeTarget?.username ?? '',
        })}
        confirmText={t('admin.identity.org.remove')}
        loading={removing}
        onConfirm={() => void removeMember()}
      />

      <ConfirmDialog
        open={transferTarget !== null}
        onOpenChange={(open) => !open && setTransferTarget(null)}
        title={t('admin.identity.org.transferConfirmTitle')}
        description={t('admin.identity.org.transferConfirmDescription', {
          name: transferTarget?.username ?? '',
        })}
        confirmText={t('admin.identity.org.transferOwner')}
        loading={transferring}
        onConfirm={() => void transferOwner()}
      />

      <Dialog open={roleTarget !== null} onOpenChange={(open) => !open && setRoleTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('admin.identity.org.editRoles')}</DialogTitle>
            <DialogDescription>{roleTarget?.username}</DialogDescription>
          </DialogHeader>
          <div className="flex flex-wrap gap-3">
            {roles.map((role) => (
              <label key={role.role_id} className="flex cursor-pointer items-center gap-1.5 text-xs">
                <input
                  type="checkbox"
                  className="accent-primary"
                  checked={editRoleIds.includes(role.role_id)}
                  disabled={role.key === 'owner'}
                  onChange={() => setEditRoleIds((current) => (
                    current.includes(role.role_id)
                      ? current.filter((id) => id !== role.role_id)
                      : [...current, role.role_id]
                  ))}
                />
                {roleDisplayName(t, role)}
              </label>
            ))}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setRoleTarget(null)}>
              {t('admin.identity.cancel')}
            </Button>
            <Button onClick={() => void saveMemberRoles()} disabled={savingRoles}>
              {savingRoles ? t('admin.identity.saving') : t('admin.identity.save')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

/**
 * 组织 owner/admin 自助管理当前组织
 *
 * 只展示当前组织，成员列表与角色配置均限定在该组织内。
 */
function OrganizationSelfService({ orgId }: { orgId: string }) {
  const { t } = useI18n()
  const [organization, setOrganization] = useState<AdminOrganization | null>(null)
  const [loading, setLoading] = useState(true)
  const [membersOpen, setMembersOpen] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      setOrganization(await adminApi.getOrganization(orgId))
    } catch {
      setOrganization(null)
    } finally {
      setLoading(false)
    }
  }, [orgId])

  useEffect(() => {
    deferTask(() => load())
  }, [load])

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
        {t('admin.identity.loading')}
      </div>
    )
  }

  if (!organization) {
    return <p className="py-10 text-sm text-muted-foreground">{t('admin.identity.org.loadFailed')}</p>
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-card px-3 py-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="truncate text-sm font-medium">{organization.name}</span>
            <Badge variant={organization.status === 'active' ? 'secondary' : 'outline'}>
              {organization.status === 'active'
                ? t('admin.identity.org.statusActive')
                : t('admin.identity.org.statusArchived')}
            </Badge>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            {organization.slug} · {t('admin.identity.org.memberCount', { count: organization.member_count })}
            {organization.owner_username ? ` · ${organization.owner_username}` : ''}
          </p>
        </div>
        <Button size="sm" onClick={() => setMembersOpen(true)}>
          <UserPlus className="mr-1 h-4 w-4" />
          {t('admin.identity.org.manageMembers')}
        </Button>
      </div>

      {membersOpen && (
        <OrganizationMembersDialog
          organization={organization}
          onClose={() => {
            setMembersOpen(false)
            void load()
          }}
          onChanged={() => void load()}
        />
      )}
    </div>
  )
}
