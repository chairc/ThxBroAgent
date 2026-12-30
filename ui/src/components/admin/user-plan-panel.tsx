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
import {
  Bot,
  Building2,
  CalendarClock,
  CalendarDays,
  Check,
  Coins,
  CreditCard,
  Crown,
  Flame,
  Gauge,
  Gift,
  HardDrive,
  Layers,
  Loader2,
  MessagesSquare,
  Pencil,
  Plus,
  Server,
  Sparkles,
  Trash2,
  User,
  Zap,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { SOURCE_LOCALE, translate, useI18n } from '@/i18n'
import type { MessageKey } from '@/i18n/types'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { adminApi } from '@/lib/api'
import type { AdminPlan, AdminUser, PlanScope } from '@/lib/api/types'
import {
  PLAN_ENTITLEMENT_FIELD_DEFS,
  PLAN_NAME_PRESETS,
  entitlementLabelKey,
  modelTierLabelKey,
  planDescriptionKey,
  planNameKey,
} from '@/lib/plan-labels'
import { deferTask } from '@/lib/ui/defer'
import { cn, formatFileSize } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'
import { PlanEntitlementField } from '@/components/admin/plan-entitlement-fields'
import { CreditPricingDialog } from '@/components/admin/credit-pricing-dialog'

type ScopeFilter = 'all' | 'personal' | 'organization'

const SCOPE_LABEL_KEYS = {
  personal: 'admin.identity.plans.scopePersonal',
  organization: 'admin.identity.plans.scopeOrganization',
  both: 'admin.identity.plans.scopeBoth',
} as const

const SCOPE_ICONS = {
  personal: User,
  organization: Building2,
  both: Layers,
} as const

const SCOPE_BADGE_CLASSES: Record<PlanScope, string> = {
  personal: 'border-primary/20 bg-primary/5 text-primary',
  organization: 'border-border bg-secondary text-secondary-foreground',
  both: 'border-border bg-muted/60 text-muted-foreground',
}

const PLAN_NAME_ICONS: Record<string, LucideIcon> = {
  Free: Sparkles,
  Pro: Zap,
  Max: Flame,
  Ultra: Crown,
  'Signup Gift': Gift,
}

const ENTITLEMENT_ICONS: Record<string, LucideIcon> = {
  'storage.bytes': HardDrive,
  'models.tier': Sparkles,
  'sessions.concurrent': MessagesSquare,
  'bots.max': Bot,
  'mcp.platform_servers.max': Server,
  'credits.monthly': Coins,
  'credits.signup_grant': Gift,
  'credits.signup_valid_days': CalendarClock,
  'credits.period_days': CalendarDays,
  'credits.token_rate': Gauge,
}

/** 计划展示名称（内置名称本地化，自定义名称原样展示） */
function displayPlanName(plan: AdminPlan, t: (key: MessageKey) => string): string {
  const key = planNameKey(plan.name)
  return key ? t(key) : plan.name
}

/** 计划展示描述（内置默认文案本地化，自定义描述原样展示） */
function displayPlanDescription(plan: AdminPlan, t: (key: MessageKey) => string): string {
  const key = planDescriptionKey(plan.name)
  if (!key) return plan.description
  const sourceDescription = translate(SOURCE_LOCALE, key)
  if (!plan.description || plan.description === sourceDescription) {
    return t(key)
  }
  return plan.description
}

/** 权益键展示名（内置键本地化，自定义键原样展示） */
function displayEntitlementLabel(key: string, t: (key: MessageKey) => string): string {
  const labelKey = entitlementLabelKey(key)
  return labelKey ? t(labelKey) : key
}

/** 权益值展示（存储容量转可读单位，模型档位本地化） */
function displayEntitlementValue(
  key: string,
  value: unknown,
  t: (key: MessageKey) => string,
): string {
  if (key === 'storage.bytes') {
    const bytes = Number(value)
    if (Number.isFinite(bytes) && bytes >= 0) {
      return formatFileSize(bytes).replace(/\.00(?= )/, '')
    }
  }
  if (key === 'models.tier') {
    const tierKey = modelTierLabelKey(String(value))
    return tierKey ? t(tierKey) : String(value)
  }
  return String(value)
}

/**
 * 订阅计划分区
 *
 * 计划卡片展示名称、描述、是否默认与计划类别，并提供编辑/删除入口；
 * 点击卡片或编辑按钮打开编辑弹窗，配置名称、描述、档位排序、计划类别与权益。
 */
export function UserPlanPanel() {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const features = useUiFeatures()
  const [plans, setPlans] = useState<AdminPlan[]>([])
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const [filter, setFilter] = useState<ScopeFilter>('all')
  const [assignOpen, setAssignOpen] = useState(false)
  const [createOpen, setCreateOpen] = useState(false)
  const [editingPlan, setEditingPlan] = useState<AdminPlan | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<AdminPlan | null>(null)
  const [creditMode, setCreditMode] = useState<'grant' | 'adjust' | null>(null)
  const [pricingOpen, setPricingOpen] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setFailed(false)
    try {
      const data = await adminApi.listPlans()
      setPlans(data.plans)
    } catch {
      setFailed(true)
      setPlans([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    deferTask(() => load())
  }, [load])

  const visiblePlans = plans.filter((plan) => {
    if (filter === 'all') return true
    const scope = plan.scope ?? 'both'
    return scope === filter || scope === 'both'
  })

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-medium">{t('admin.identity.plans.title')}</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {t('admin.identity.plans.description')}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">{t('admin.identity.plans.noteOrgWins')}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="outline" onClick={() => setCreateOpen(true)}>
            <Plus className="size-4" aria-hidden />
            {t('admin.identity.plans.createTitle')}
          </Button>
          {features.credits_admin && (
            <>
              <Button size="sm" variant="outline" onClick={() => setCreditMode('grant')}>
                {t('admin.identity.plans.creditsGrant')}
              </Button>
              <Button size="sm" variant="outline" onClick={() => setCreditMode('adjust')}>
                {t('admin.identity.plans.adjustCredits')}
              </Button>
              <Button size="sm" variant="outline" onClick={() => setPricingOpen(true)}>
                {t('admin.identity.plans.creditsPricing')}
              </Button>
            </>
          )}
          <Button size="sm" onClick={() => setAssignOpen(true)}>
            {t('admin.identity.plans.assignTitle')}
          </Button>
        </div>
      </div>

      {/* 类别筛选 */}
      <div className="flex w-fit flex-wrap items-center gap-1 rounded-lg border border-border/60 bg-muted/30 p-1">
        {([
          ['all', 'admin.identity.plans.scopeFilterAll'],
          ['personal', 'admin.identity.plans.scopeFilterPersonal'],
          ['organization', 'admin.identity.plans.scopeFilterOrganization'],
        ] as const).map(([value, key]) => (
          <Button
            key={value}
            size="sm"
            variant="ghost"
            aria-pressed={filter === value}
            className={cn(
              'h-7 px-3 text-xs',
              filter === value && 'bg-background text-foreground shadow-xs hover:bg-background',
            )}
            onClick={() => setFilter(value)}
          >
            {t(key)}
          </Button>
        ))}
      </div>

      {loading ? (
        <div className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
          {t('admin.identity.loading')}
        </div>
      ) : failed ? (
        <p className="py-10 text-sm text-muted-foreground">{t('admin.identity.plans.loadFailed')}</p>
      ) : visiblePlans.length === 0 ? (
        <p className={cn('py-10 text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
          {t('admin.identity.plans.empty')}
        </p>
      ) : (
        <div className="min-h-0 flex-1 overflow-y-auto pr-1">
          <div className={cn('grid grid-cols-1 content-start gap-4 pb-1 sm:grid-cols-2 xl:grid-cols-4', motionEnabled && 'motion-fade-up')}>
            {visiblePlans.map((plan, index) => {
              const name = displayPlanName(plan, t)
              const description = displayPlanDescription(plan, t)
              const scope = plan.scope ?? 'both'
              const ScopeIcon = SCOPE_ICONS[scope]
              const PlanIcon = PLAN_NAME_ICONS[plan.name] ?? CreditCard
              const entitlementEntries = Object.entries(plan.entitlements)
              return (
                <div
                  key={plan.key}
                  className={cn(
                    'group relative flex flex-col overflow-hidden rounded-2xl border bg-card p-4 shadow-xs transition-all duration-200 hover:shadow-md',
                    plan.is_default
                      ? 'border-primary/30 hover:border-primary/50'
                      : 'border-border/60 hover:border-border',
                    motionEnabled && 'motion-list-item',
                  )}
                  style={
                    motionEnabled
                      ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                      : undefined
                  }
                >
                  <button
                    type="button"
                    className="flex flex-1 flex-col gap-3 rounded-lg text-left outline-none focus-visible:ring-2 focus-visible:ring-ring/50 cursor-pointer"
                    onClick={() => setEditingPlan(plan)}
                  >
                    <div className="flex items-start gap-3">
                      <span
                        className={cn(
                          'flex size-10 shrink-0 items-center justify-center rounded-xl transition-colors',
                          plan.is_default
                            ? 'bg-primary text-primary-foreground shadow-sm shadow-primary/20'
                            : 'border border-primary/15 bg-primary/10 text-primary group-hover:bg-primary/15',
                        )}
                      >
                        <PlanIcon className="size-5" aria-hidden />
                      </span>
                      <div className="min-w-0 flex-1 space-y-1.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="truncate text-base font-semibold tracking-tight text-foreground">
                            {name}
                          </span>
                          {plan.is_default && (
                            <Badge
                              variant="outline"
                              className="border-primary/20 bg-primary/10 text-primary"
                            >
                              <Sparkles className="size-3" aria-hidden />
                              {t('admin.identity.plans.defaultBadge')}
                            </Badge>
                          )}
                          <Badge
                            variant="outline"
                            className={cn('font-normal', SCOPE_BADGE_CLASSES[scope])}
                          >
                            <ScopeIcon className="size-3" aria-hidden />
                            {t(SCOPE_LABEL_KEYS[scope])}
                          </Badge>
                        </div>
                        <p
                          className="line-clamp-2 text-xs leading-relaxed text-muted-foreground"
                          title={description || undefined}
                        >
                          {description || '—'}
                        </p>
                      </div>
                    </div>
                    <div className="space-y-2 border-t border-border/60 pt-3">
                      <p className="text-xs font-medium text-muted-foreground">
                        {t('admin.identity.plans.entitlements')}
                      </p>
                      {entitlementEntries.length > 0 ? (
                        <ul className="space-y-1.5">
                          {entitlementEntries.map(([key, value]) => {
                            const EntitlementIcon = ENTITLEMENT_ICONS[key] ?? Check
                            return (
                              <li key={key} className="flex items-start gap-2 text-xs leading-5">
                                <EntitlementIcon
                                  className="mt-0.5 size-3.5 shrink-0 text-muted-foreground"
                                  aria-hidden
                                />
                                <span className="min-w-0 text-muted-foreground">
                                  {displayEntitlementLabel(key, t)}
                                  <span className="ml-1 font-medium text-foreground">
                                    {displayEntitlementValue(key, value, t)}
                                  </span>
                                </span>
                              </li>
                            )
                          })}
                        </ul>
                      ) : (
                        <p className="text-xs text-muted-foreground">
                          {t('admin.identity.plans.noEntitlements')}
                        </p>
                      )}
                    </div>
                  </button>
                  <div className="mt-4 flex items-center gap-2 border-t border-border/60 pt-3">
                    <Button
                      size="sm"
                      className="h-8 flex-1"
                      onClick={() => setEditingPlan(plan)}
                    >
                      <Pencil className="size-3.5" aria-hidden />
                      {t('admin.identity.plans.edit')}
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-8 text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                      onClick={() => setDeleteTarget(plan)}
                    >
                      <Trash2 className="size-3.5" aria-hidden />
                      {t('admin.identity.delete')}
                    </Button>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      <p className="text-xs text-muted-foreground">{t('admin.identity.plans.entitlementHint')}</p>

      <AssignSubscriptionDialog
        open={assignOpen}
        onOpenChange={setAssignOpen}
        plans={plans}
      />
      <PlanFormDialog
        open={createOpen}
        plan={null}
        onOpenChange={setCreateOpen}
        onSaved={() => void load()}
      />
      <PlanFormDialog
        open={editingPlan !== null}
        plan={editingPlan}
        onOpenChange={(open) => {
          if (!open) setEditingPlan(null)
        }}
        onSaved={() => void load()}
      />
      <DeletePlanDialog
        plan={deleteTarget}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
        onDeleted={() => void load()}
      />
      <CreditOpsDialog
        mode={creditMode}
        onOpenChange={(open) => setCreditMode(open ? creditMode : null)}
        onDone={() => void load()}
      />
      <CreditPricingDialog open={pricingOpen} onOpenChange={setPricingOpen} />
    </div>
  )
}

/** 按主体类型过滤可选计划（personal→仅用户、organization→仅组织、both 皆可） */
function plansForSubject(plans: AdminPlan[], subject: 'user' | 'org'): AdminPlan[] {
  const expected: PlanScope = subject === 'org' ? 'organization' : 'personal'
  return plans.filter((plan) => {
    const scope = plan.scope ?? 'both'
    return plan.status === 'active' && (scope === 'both' || scope === expected)
  })
}

/** 分配订阅弹窗（用户按用户名/手机号模糊搜索，组织按 ID） */
function AssignSubscriptionDialog({
  open,
  onOpenChange,
  plans,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  plans: AdminPlan[]
}) {
  const { t } = useI18n()
  const [subjectType, setSubjectType] = useState<'user' | 'org'>('user')
  const [orgId, setOrgId] = useState('')
  const [selectedUser, setSelectedUser] = useState<AdminUser | null>(null)
  const [query, setQuery] = useState('')
  /** 最近一次完成的搜索结果(绑定关键词, 供渲染期派生 loading 与空结果) */
  const [searchState, setSearchState] = useState<{ keyword: string; users: AdminUser[] } | null>(null)
  const [planUuid, setPlanUuid] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const selectable = plansForSubject(plans, subjectType)
  /** 当前生效的搜索关键词(非用户主体或空输入时不搜索) */
  const activeKeyword = subjectType === 'user' ? query.trim() : ''
  const results = activeKeyword && searchState?.keyword === activeKeyword ? searchState.users : []
  const searching = activeKeyword !== '' && searchState?.keyword !== activeKeyword

  useEffect(() => {
    if (!open || subjectType !== 'user') return
    const keyword = query.trim()
    if (!keyword) return
    let alive = true
    const timer = setTimeout(() => {
      adminApi
        .listUsers({ search: keyword, page: 1, page_size: 10 })
        .then((data) => {
          if (alive) setSearchState({ keyword, users: data.users.slice(0, 10) })
        })
        .catch(() => {
          if (alive) setSearchState({ keyword, users: [] })
        })
    }, 300)
    return () => {
      alive = false
      clearTimeout(timer)
    }
  }, [open, subjectType, query])

  const targetId = subjectType === 'user' ? (selectedUser?.user_id ?? '') : orgId.trim()

  const submit = async () => {
    setSubmitting(true)
    try {
      if (subjectType === 'user') {
        await adminApi.assignUserSubscription(targetId, { plan_key: planUuid })
      } else {
        await adminApi.assignOrganizationSubscription(targetId, { plan_key: planUuid })
      }
      toast.success(t('admin.identity.plans.assignSuccess'))
      onOpenChange(false)
      setOrgId('')
      setSelectedUser(null)
      setQuery('')
      setSearchState(null)
      setPlanUuid('')
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.plans.assignFailed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('admin.identity.plans.assignTitle')}</DialogTitle>
          <DialogDescription>{t('admin.identity.plans.noteOrgWins')}</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label>{t('admin.identity.plans.assignTitle')}</Label>
            <Select
              value={subjectType}
              onValueChange={(value) => {
                setSubjectType(value as 'user' | 'org')
                setPlanUuid('')
                setSelectedUser(null)
                setOrgId('')
                setQuery('')
                setSearchState(null)
              }}
            >
              <SelectTrigger ariaLabel={t('admin.identity.plans.assignTitle')}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="user">{t('admin.identity.plans.assignUser')}</SelectItem>
                <SelectItem value="org">{t('admin.identity.plans.assignOrg')}</SelectItem>
              </SelectContent>
            </Select>
          </div>
          {subjectType === 'user' ? (
            <div className="space-y-1.5">
              <Label htmlFor="subscription-user-search">
                {t('admin.identity.plans.assignTarget')}
              </Label>
              <Input
                id="subscription-user-search"
                value={query}
                placeholder={t('admin.identity.plans.searchUserPlaceholder')}
                onChange={(event) => {
                  setQuery(event.target.value)
                  setSelectedUser(null)
                }}
              />
              {searching && (
                <p className="text-xs text-muted-foreground">{t('admin.identity.loading')}</p>
              )}
              {!searching && activeKeyword !== '' && results.length === 0 && !selectedUser && (
                <p className="text-xs text-muted-foreground">
                  {t('admin.identity.plans.searchNoResults')}
                </p>
              )}
              {results.length > 0 && (
                <ul className="max-h-40 overflow-y-auto rounded-md border">
                  {results.map((user) => (
                    <li key={user.user_id}>
                      <button
                        type="button"
                        className="flex w-full items-center justify-between gap-2 px-2 py-1.5 text-left text-xs hover:bg-muted"
                        onClick={() => {
                          setSelectedUser(user)
                          setQuery('')
                          setSearchState(null)
                        }}
                      >
                        <span className="truncate font-medium">{user.username}</span>
                        <span className="truncate text-muted-foreground">
                          {user.phone || user.email || user.user_id}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {selectedUser && (
                <p className="text-xs text-muted-foreground">
                  {t('admin.identity.plans.selectedUser')}: {selectedUser.username}
                  {selectedUser.phone ? ` · ${selectedUser.phone}` : ''}
                </p>
              )}
            </div>
          ) : (
            <div className="space-y-1.5">
              <Label htmlFor="subscription-subject">{t('admin.identity.plans.subjectId')}</Label>
              <Input
                id="subscription-subject"
                value={orgId}
                onChange={(event) => setOrgId(event.target.value)}
              />
            </div>
          )}
          <div className="space-y-1.5">
            <Label>{t('admin.identity.org.plan')}</Label>
            <Select value={planUuid} onValueChange={setPlanUuid}>
              <SelectTrigger ariaLabel={t('admin.identity.org.plan')}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {selectable.map((plan) => {
                  const key = planNameKey(plan.name)
                  return (
                    <SelectItem key={plan.key} value={plan.key}>
                      {key ? t(key) : plan.name}
                    </SelectItem>
                  )
                })}
              </SelectContent>
            </Select>
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('admin.identity.cancel')}
          </Button>
          <Button
            onClick={() => void submit()}
            disabled={submitting || !targetId || !planUuid}
          >
            {submitting ? t('admin.identity.saving') : t('admin.identity.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

const PLAN_ENTITLEMENT_KINDS: Record<string, 'int' | 'string'> = Object.fromEntries(
  PLAN_ENTITLEMENT_FIELD_DEFS.map((field) => [field.key, field.kind]),
)

type EntitlementEntry = {
  id: number
  key: string
  value: string
}

let entitlementEntrySequence = 0

function nextEntitlementEntryId(): number {
  entitlementEntrySequence += 1
  return entitlementEntrySequence
}

/** 按计划已有权益生成编辑条目（新建计划预置全部内置权益字段） */
function createEntitlementEntries(plan: AdminPlan | null): EntitlementEntry[] {
  if (plan) {
    return Object.entries(plan.entitlements).map(([key, value]) => ({
      id: nextEntitlementEntryId(),
      key,
      value: String(value),
    }))
  }
  return PLAN_ENTITLEMENT_FIELD_DEFS.map((field) => ({
    id: nextEntitlementEntryId(),
    key: field.key,
    value: field.defaultValue,
  }))
}

/** 按权益字段定义与原始类型把条目转换为提交值；非法数字/空键/重复键返回 null */
function parseEntitlementEntries(
  entries: EntitlementEntry[],
  plan: AdminPlan | null,
): Record<string, unknown> | null {
  const entitlements: Record<string, unknown> = {}
  for (const entry of entries) {
    const key = entry.key.trim()
    if (!key) {
      if (entry.value.trim()) return null
      continue
    }
    if (key in entitlements) return null
    const original = plan?.entitlements[key]
    const knownKind = PLAN_ENTITLEMENT_KINDS[key] as 'int' | 'string' | undefined
    const kind: 'int' | 'string' | 'bool' = knownKind
      ?? (typeof original === 'boolean' ? 'bool' : typeof original === 'number' ? 'int' : 'string')
    if (kind === 'bool') {
      entitlements[key] = entry.value === 'true'
      continue
    }
    const trimmed = entry.value.trim()
    if (!trimmed) continue
    if (kind === 'int') {
      const parsed = Number(trimmed)
      if (!Number.isFinite(parsed)) return null
      entitlements[key] = parsed
      continue
    }
    entitlements[key] = trimmed
  }
  return entitlements
}

/** 新建 / 编辑计划弹窗（plan 为空表示新建） */
function PlanFormDialog({
  open,
  plan,
  onOpenChange,
  onSaved,
}: {
  open: boolean
  plan: AdminPlan | null
  onOpenChange: (open: boolean) => void
  onSaved: () => void
}) {
  const { t } = useI18n()
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>
            {t(plan ? 'admin.identity.plans.editTitle' : 'admin.identity.plans.createTitle')}
          </DialogTitle>
          <DialogDescription>{t('admin.identity.plans.entitlementHint')}</DialogDescription>
        </DialogHeader>
        {open && (
          <PlanFormFields
            key={plan?.key ?? 'create'}
            plan={plan}
            onOpenChange={onOpenChange}
            onSaved={onSaved}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

/** 计划表单主体：随弹窗挂载按计划初始化状态，避免在 effect 中同步回填 */
function PlanFormFields({
  plan,
  onOpenChange,
  onSaved,
}: {
  plan: AdminPlan | null
  onOpenChange: (open: boolean) => void
  onSaved: () => void
}) {
  const { t } = useI18n()
  const isEdit = plan !== null
  const [name, setName] = useState(plan?.name ?? '')
  const [description, setDescription] = useState(plan?.description ?? '')
  const [rank, setRank] = useState(String(plan?.rank ?? 0))
  const [scope, setScope] = useState<PlanScope>(plan?.scope ?? 'personal')
  const [entitlementEntries, setEntitlementEntries] = useState<EntitlementEntry[]>(
    () => createEntitlementEntries(plan),
  )
  const [submitting, setSubmitting] = useState(false)

  const isPreset = (PLAN_NAME_PRESETS as readonly string[]).includes(name)
  const presetValue = isPreset ? name : 'custom'

  const addEntitlement = (value: string) => {
    if (value === '__custom__') {
      setEntitlementEntries((current) => [
        ...current,
        { id: nextEntitlementEntryId(), key: '', value: '' },
      ])
      return
    }
    const def = PLAN_ENTITLEMENT_FIELD_DEFS.find((field) => field.key === value)
    setEntitlementEntries((current) => [
      ...current,
      { id: nextEntitlementEntryId(), key: value, value: def?.defaultValue ?? '' },
    ])
  }

  const updateEntitlement = (
    id: number,
    patch: Partial<Pick<EntitlementEntry, 'key' | 'value'>>,
  ) => {
    setEntitlementEntries((current) => current.map((entry) => (
      entry.id === id ? { ...entry, ...patch } : entry
    )))
  }

  const removeEntitlement = (id: number) => {
    setEntitlementEntries((current) => current.filter((entry) => entry.id !== id))
  }

  const availableEntitlementDefs = PLAN_ENTITLEMENT_FIELD_DEFS.filter(
    (field) => !entitlementEntries.some((entry) => entry.key === field.key),
  )

  const submit = async () => {
    const entitlements = parseEntitlementEntries(entitlementEntries, plan)
    const failureKey = isEdit ? 'admin.identity.plans.saveFailed' : 'admin.identity.plans.createFailed'
    if (!entitlements) {
      toast.error(t(failureKey))
      return
    }
    setSubmitting(true)
    try {
      if (plan) {
        await adminApi.updatePlan(plan.key, {
          name: name.trim(),
          description: description.trim(),
          rank: Number(rank) || 0,
          scope,
          entitlements,
        })
        toast.success(t('admin.identity.plans.saveSuccess'))
      } else {
        await adminApi.createPlan({
          name: name.trim(),
          description: description.trim(),
          rank: Number(rank) || 0,
          scope: scope === 'both' ? 'personal' : scope,
          entitlements,
        })
        toast.success(t('admin.identity.plans.createSuccess'))
      }
      onOpenChange(false)
      onSaved()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t(failureKey))
    } finally {
      setSubmitting(false)
    }
  }

  const fieldIdPrefix = isEdit ? 'plan-edit' : 'plan-create'

  return (
    <>
      <div className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor={`${fieldIdPrefix}-name`}>
            {t(isEdit ? 'admin.identity.plans.planName' : 'admin.identity.plans.createName')}
          </Label>
          <div className="flex items-center gap-1.5">
            <Select
              value={presetValue}
              onValueChange={(next) => setName(next === 'custom' ? '' : next)}
            >
              <SelectTrigger className="h-9 w-28 text-sm" ariaLabel={t('admin.identity.plans.namePreset')}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {PLAN_NAME_PRESETS.map((preset) => (
                  <SelectItem key={preset} value={preset}>{preset}</SelectItem>
                ))}
                <SelectItem value="custom">
                  {t('admin.identity.plans.namePresetCustom')}
                </SelectItem>
              </SelectContent>
            </Select>
            <Input
              id={`${fieldIdPrefix}-name`}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </div>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor={`${fieldIdPrefix}-description`}>
            {t(isEdit ? 'admin.identity.plans.planDescription' : 'admin.identity.plans.createDescription')}
          </Label>
          <Input
            id={`${fieldIdPrefix}-description`}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <Label htmlFor={`${fieldIdPrefix}-rank`}>{t('admin.identity.plans.createRank')}</Label>
            <Input
              id={`${fieldIdPrefix}-rank`}
              type="number"
              value={rank}
              onChange={(event) => setRank(event.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label>{t('admin.identity.plans.createScope')}</Label>
            <Select
              value={scope}
              onValueChange={(value) => setScope(value as PlanScope)}
            >
              <SelectTrigger ariaLabel={t('admin.identity.plans.createScope')}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="personal">{t('admin.identity.plans.scopePersonal')}</SelectItem>
                <SelectItem value="organization">{t('admin.identity.plans.scopeOrganization')}</SelectItem>
                {isEdit && (
                  <SelectItem value="both">{t('admin.identity.plans.scopeBoth')}</SelectItem>
                )}
              </SelectContent>
            </Select>
          </div>
        </div>
        <div className="space-y-3 rounded-xl border border-border/60 bg-muted/20 p-4">
          <p className="text-sm font-medium">{t('admin.identity.plans.entitlements')}</p>
          <div className="space-y-2.5">
            {entitlementEntries.length === 0 && (
              <p className="text-xs text-muted-foreground">{t('admin.identity.plans.noEntitlements')}</p>
            )}
            {entitlementEntries.map((entry) => {
              const def = PLAN_ENTITLEMENT_FIELD_DEFS.find((field) => field.key === entry.key)
              return (
                <div key={entry.id} className="flex items-center gap-1.5">
                  {def ? (
                    <div className="min-w-0 flex-1">
                      <PlanEntitlementField
                        entitlementKey={entry.key}
                        value={entry.value}
                        originalValue={plan?.entitlements[entry.key] ?? (def.kind === 'int' ? 0 : '')}
                        onChange={(next) => updateEntitlement(entry.id, { value: next })}
                      />
                    </div>
                  ) : (
                    <>
                      <Input
                        className="h-8 min-w-0 flex-1 text-xs"
                        value={entry.key}
                        placeholder={t('admin.identity.plans.entitlementKey')}
                        aria-label={t('admin.identity.plans.entitlementKey')}
                        onChange={(event) => updateEntitlement(entry.id, { key: event.target.value })}
                      />
                      <Input
                        className="h-8 w-24 text-xs"
                        value={entry.value}
                        placeholder={t('admin.identity.plans.entitlementValue')}
                        aria-label={t('admin.identity.plans.entitlementValue')}
                        onChange={(event) => updateEntitlement(entry.id, { value: event.target.value })}
                      />
                    </>
                  )}
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    className="shrink-0 text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                    aria-label={t('admin.identity.plans.removeEntitlement')}
                    onClick={() => removeEntitlement(entry.id)}
                  >
                    <Trash2 className="size-3.5" aria-hidden />
                  </Button>
                </div>
              )
            })}
          </div>
          <Select value="" onValueChange={addEntitlement}>
            <SelectTrigger className="h-8 w-full text-xs" ariaLabel={t('admin.identity.plans.addEntitlement')}>
              <SelectValue placeholder={t('admin.identity.plans.addEntitlement')} />
            </SelectTrigger>
            <SelectContent>
              {availableEntitlementDefs.map((field) => (
                <SelectItem key={field.key} value={field.key}>
                  {displayEntitlementLabel(field.key, t)}
                </SelectItem>
              ))}
              <SelectItem value="__custom__">{t('admin.identity.plans.customEntitlement')}</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>
      <DialogFooter>
        <Button variant="outline" onClick={() => onOpenChange(false)}>
          {t('admin.identity.cancel')}
        </Button>
        <Button
          disabled={submitting || !name.trim()}
          onClick={() => void submit()}
        >
          {submitting
            ? t('admin.identity.saving')
            : t(isEdit ? 'admin.identity.save' : 'admin.identity.plans.createSubmit')}
        </Button>
      </DialogFooter>
    </>
  )
}

/** 删除计划确认弹窗 */
function DeletePlanDialog({
  plan,
  onOpenChange,
  onDeleted,
}: {
  plan: AdminPlan | null
  onOpenChange: (open: boolean) => void
  onDeleted: () => void
}) {
  const { t } = useI18n()
  const [submitting, setSubmitting] = useState(false)
  const open = plan !== null

  const submit = async () => {
    if (!plan) return
    setSubmitting(true)
    try {
      await adminApi.deletePlan(plan.key)
      toast.success(t('admin.identity.plans.deleteSuccess'))
      onOpenChange(false)
      onDeleted()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.plans.deleteFailed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('admin.identity.plans.deleteTitle')}</DialogTitle>
          <DialogDescription>
            {plan ? t('admin.identity.plans.deleteConfirm', { name: displayPlanName(plan, t) }) : ''}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('admin.identity.cancel')}
          </Button>
          <Button
            variant="destructive"
            disabled={submitting}
            onClick={() => void submit()}
          >
            {submitting ? t('admin.identity.saving') : t('admin.identity.delete')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** 额度发放 / 调整弹窗 */
function CreditOpsDialog({
  mode,
  onOpenChange,
  onDone,
}: {
  mode: 'grant' | 'adjust' | null
  onOpenChange: (open: boolean) => void
  onDone: () => void
}) {
  const { t } = useI18n()
  const [ownerType, setOwnerType] = useState<'user' | 'org'>('user')
  const [ownerId, setOwnerId] = useState('')
  const [amount, setAmount] = useState('')
  const [reason, setReason] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const open = mode !== null

  const submit = async () => {
    const numericAmount = Number(amount)
    if (!ownerId.trim() || !Number.isFinite(numericAmount) || numericAmount === 0) return
    setSubmitting(true)
    try {
      if (mode === 'adjust') {
        await adminApi.adjustCredits({
          owner_type: ownerType,
          owner_id: ownerId.trim(),
          amount: numericAmount,
          reason: reason.trim(),
        })
        toast.success(t('admin.identity.plans.adjustSuccess'))
      } else {
        await adminApi.grantPlanCredits('manual', {
          owner_type: ownerType,
          owner_id: ownerId.trim(),
          amount: numericAmount,
          reason: reason.trim(),
        })
        toast.success(t('admin.identity.plans.creditsGrantSuccess'))
      }
      onOpenChange(false)
      setOwnerId('')
      setAmount('')
      setReason('')
      onDone()
    } catch (error) {
      toast.error(
        error instanceof Error
          ? error.message
          : t(mode === 'adjust' ? 'admin.identity.plans.creditsGrantFailed' : 'admin.identity.plans.creditsGrantFailed')
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {mode === 'adjust'
              ? t('admin.identity.plans.adjustCredits')
              : t('admin.identity.plans.creditsGrant')}
          </DialogTitle>
          <DialogDescription>
            {mode === 'adjust'
              ? t('admin.identity.plans.adjustAmount')
              : t('admin.identity.plans.creditsGrantAmount')}
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label>{t('admin.identity.plans.assignTitle')}</Label>
            <Select value={ownerType} onValueChange={(value) => setOwnerType(value as 'user' | 'org')}>
              <SelectTrigger ariaLabel={t('admin.identity.plans.assignTitle')}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="user">{t('admin.identity.plans.assignUser')}</SelectItem>
                <SelectItem value="org">{t('admin.identity.plans.assignOrg')}</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="credit-ops-owner">{t('admin.identity.plans.subjectId')}</Label>
            <Input
              id="credit-ops-owner"
              value={ownerId}
              onChange={(event) => setOwnerId(event.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="credit-ops-amount">
              {mode === 'adjust'
                ? t('admin.identity.plans.adjustAmount')
                : t('admin.identity.plans.creditsGrantAmount')}
            </Label>
            <Input
              id="credit-ops-amount"
              type="number"
              step="0.01"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="credit-ops-reason">
              {mode === 'adjust'
                ? t('admin.identity.plans.adjustReason')
                : t('admin.identity.plans.creditsGrantReason')}
            </Label>
            <Input
              id="credit-ops-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('admin.identity.cancel')}
          </Button>
          <Button disabled={submitting} onClick={() => void submit()}>
            {submitting ? t('admin.identity.saving') : t('admin.identity.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
