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
import { CreditCard, Loader2 } from 'lucide-react'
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
import { useI18n } from '@/i18n/provider'
import { adminApi } from '@/lib/api'
import type { AdminPlan } from '@/lib/api/types'
import { deferTask } from '@/lib/ui/defer'
import { cn } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'

/**
 * 订阅计划分区
 *
 * 计划只承载权益（配额与能力上限），不产出权限码；
 * 权益值按原始类型回写（布尔/数字/字符串），避免把配额改成字符串。
 */
export function UserPlanPanel() {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [plans, setPlans] = useState<AdminPlan[]>([])
  const [drafts, setDrafts] = useState<Record<string, Record<string, string>>>({})
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const [savingKey, setSavingKey] = useState('')
  const [assignOpen, setAssignOpen] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setFailed(false)
    try {
      const data = await adminApi.listPlans()
      setPlans(data.plans)
      setDrafts(Object.fromEntries(data.plans.map((plan) => [
        plan.key,
        Object.fromEntries(
          Object.entries(plan.entitlements).map(([key, value]) => [key, String(value)]),
        ),
      ])))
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

  const savePlan = async (plan: AdminPlan) => {
    const draft = drafts[plan.key] ?? {}
    const entitlements: Record<string, unknown> = {}
    for (const [key, raw] of Object.entries(draft)) {
      const original = plan.entitlements[key]
      if (typeof original === 'boolean') {
        entitlements[key] = raw === 'true'
        continue
      }
      if (typeof original === 'number') {
        const parsed = Number(raw)
        if (!Number.isFinite(parsed)) {
          toast.error(t('admin.identity.plans.saveFailed'))
          return
        }
        entitlements[key] = parsed
        continue
      }
      entitlements[key] = raw
    }
    setSavingKey(plan.key)
    try {
      await adminApi.updatePlan(plan.key, { entitlements })
      toast.success(t('admin.identity.plans.saveSuccess'))
      await load()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.plans.saveFailed'))
    } finally {
      setSavingKey('')
    }
  }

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
        <Button size="sm" onClick={() => setAssignOpen(true)}>
          {t('admin.identity.plans.assignTitle')}
        </Button>
      </div>

      {loading ? (
        <div className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
          {t('admin.identity.loading')}
        </div>
      ) : failed ? (
        <p className="py-10 text-sm text-muted-foreground">{t('admin.identity.plans.loadFailed')}</p>
      ) : plans.length === 0 ? (
        <p className={cn('py-10 text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('admin.identity.plans.empty')}</p>
      ) : (
        <div className={cn('grid min-h-0 flex-1 gap-3 overflow-y-auto pr-1 md:grid-cols-2 xl:grid-cols-4', motionEnabled && 'motion-fade-up')}>
          {plans.map((plan, index) => (
            <div
              key={plan.key}
              className={cn('flex flex-col gap-2 rounded-lg border bg-card p-3', motionEnabled && 'motion-list-item')}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                  : undefined
              }
            >
              <div className="flex items-center gap-2">
                <CreditCard className="h-4 w-4 text-muted-foreground" aria-hidden />
                <span className="text-sm font-medium">{plan.name}</span>
                {plan.is_default && (
                  <Badge variant="secondary">{t('admin.identity.plans.defaultBadge')}</Badge>
                )}
              </div>
              <p className="min-h-[32px] text-xs text-muted-foreground">{plan.description}</p>
              <div className="space-y-1.5">
                <p className="text-xs font-medium">{t('admin.identity.plans.entitlements')}</p>
                {Object.entries(drafts[plan.key] ?? {}).map(([key, value]) => (
                  <div key={key} className="flex items-center gap-2">
                    <span className="min-w-0 flex-1 truncate font-mono text-[11px] text-muted-foreground">
                      {key}
                    </span>
                    <Input
                      className="h-7 w-24 text-xs"
                      value={value}
                      aria-label={key}
                      onChange={(event) => setDrafts((current) => ({
                        ...current,
                        [plan.key]: { ...current[plan.key], [key]: event.target.value },
                      }))}
                    />
                  </div>
                ))}
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void savePlan(plan)}
                disabled={savingKey === plan.key}
              >
                {savingKey === plan.key ? t('admin.identity.saving') : t('admin.identity.save')}
              </Button>
            </div>
          ))}
        </div>
      )}

      <p className="text-xs text-muted-foreground">{t('admin.identity.plans.entitlementHint')}</p>

      <AssignSubscriptionDialog
        open={assignOpen}
        onOpenChange={setAssignOpen}
        plans={plans}
      />
    </div>
  )
}

/** 分配订阅弹窗（用户或组织） */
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
  const [subjectId, setSubjectId] = useState('')
  const [planKey, setPlanKey] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const submit = async () => {
    setSubmitting(true)
    try {
      if (subjectType === 'user') {
        await adminApi.assignUserSubscription(subjectId.trim(), { plan_key: planKey })
      } else {
        await adminApi.assignOrganizationSubscription(subjectId.trim(), { plan_key: planKey })
      }
      toast.success(t('admin.identity.plans.assignSuccess'))
      onOpenChange(false)
      setSubjectId('')
      setPlanKey('')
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
            <Select value={subjectType} onValueChange={(value) => setSubjectType(value as 'user' | 'org')}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="user">{t('admin.identity.plans.assignUser')}</SelectItem>
                <SelectItem value="org">{t('admin.identity.plans.assignOrg')}</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="subscription-subject">{t('admin.identity.plans.subjectId')}</Label>
            <Input
              id="subscription-subject"
              value={subjectId}
              onChange={(event) => setSubjectId(event.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label>{t('admin.identity.org.plan')}</Label>
            <Select value={planKey} onValueChange={setPlanKey}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {plans.map((plan) => (
                  <SelectItem key={plan.key} value={plan.key}>{plan.name}</SelectItem>
                ))}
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
            disabled={submitting || !subjectId.trim() || !planKey}
          >
            {submitting ? t('admin.identity.saving') : t('admin.identity.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
