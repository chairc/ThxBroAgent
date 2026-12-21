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
 * 设置-套餐积分面板
 *
 * 展示当前套餐状态、额度来源与剩余、有效期、积分流水；提供升级套餐与充值积分入口
 * （升级切换订阅并发放新周期额度，充值即时入账）。所有数据来自 `/api/user-subscription/*`。
 */
import { useCallback, useEffect, useState } from 'react'
import { CreditCard, Loader2, RefreshCw, Wallet } from 'lucide-react'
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
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import { subscriptionApi } from '@/lib/api'
import type {
  CreditLedgerData,
  PlanCreditsSummary,
  PlanCreditSource,
  UserSubscriptionPlan,
} from '@/lib/api/types'
import { planDescriptionKey, planNameKey } from '@/lib/plan-labels'
import { cn } from '@/lib/utils'
import { deferTask } from '@/lib/ui/defer'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'

const SOURCE_LABEL_KEYS: Record<PlanCreditSource['source'], MessageKey> = {
  organization: 'settings.plan.sourceOrganization',
  personal: 'settings.plan.sourcePersonal',
  credits: 'settings.plan.sourceCredits',
}

const REASON_KEYS: Record<string, MessageKey> = {
  signup_grant: 'settings.plan.reasonSignupGrant',
  plan_cycle: 'settings.plan.reasonPlanCycle',
  admin_grant: 'settings.plan.reasonAdminGrant',
  chat_consume: 'settings.plan.reasonChatConsume',
  period_expire: 'settings.plan.reasonPeriodExpire',
  overflow: 'settings.plan.reasonOverflow',
  recharge: 'settings.plan.reasonRecharge',
  admin_adjust: 'settings.plan.reasonAdminAdjust',
}

const DIRECTION_KEYS: Record<string, MessageKey> = {
  grant: 'settings.plan.ledgerGrant',
  consume: 'settings.plan.ledgerConsume',
  expire: 'settings.plan.ledgerExpire',
  adjust: 'settings.plan.ledgerAdjust',
}

/** 格式化时间（空值返回覆盖文案） */
function formatDateTime(value: string | null | undefined, fallback: string): string {
  if (!value) return fallback
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return fallback
  return parsed.toLocaleString()
}

/** 格式化积分（整数原样展示，小数最多保留两位） */
function formatCredits(value: number | null | undefined): string {
  const numeric = Number(value ?? 0)
  if (!Number.isFinite(numeric)) return '0'
  return Number.isInteger(numeric) ? String(numeric) : numeric.toFixed(2)
}

export function PanelPlan() {
  const { t } = useI18n()
  const [summary, setSummary] = useState<PlanCreditsSummary | null>(null)
  const [ledger, setLedger] = useState<CreditLedgerData | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [failed, setFailed] = useState(false)
  const [upgradeOpen, setUpgradeOpen] = useState(false)
  const [rechargeOpen, setRechargeOpen] = useState(false)
  const [plans, setPlans] = useState<UserSubscriptionPlan[]>([])
  const [plansLoading, setPlansLoading] = useState(false)
  const [rechargeAmount, setRechargeAmount] = useState('')
  const [upgradingKey, setUpgradingKey] = useState<string | null>(null)
  const [recharging, setRecharging] = useState(false)

  const load = useCallback(async (options?: { keepContent?: boolean }) => {
    const keepContent = Boolean(options?.keepContent)
    if (!keepContent) setLoading(true)
    setFailed(false)
    try {
      const [summaryData, ledgerData] = await Promise.all([
        subscriptionApi.getSummary(),
        subscriptionApi.getLedger(1, 20),
      ])
      setSummary(summaryData)
      setLedger(ledgerData)
    } catch {
      if (keepContent) {
        toast.error(t('settings.plan.loadFailed'))
      } else {
        setFailed(true)
      }
    } finally {
      if (!keepContent) setLoading(false)
    }
  }, [t])

  useEffect(() => {
    deferTask(() => load())
  }, [load])

  const handleRefresh = async () => {
    if (loading || refreshing) return
    setRefreshing(true)
    try {
      await Promise.all([
        load({ keepContent: true }),
        new Promise((resolve) => setTimeout(resolve, 450)),
      ])
    } finally {
      setRefreshing(false)
    }
  }

  const loadMore = async () => {
    if (!ledger) return
    try {
      const next = await subscriptionApi.getLedger(ledger.page + 1, ledger.page_size)
      setLedger({
        ...next,
        items: [...ledger.items, ...next.items],
      })
    } catch {
      // 静默失败：保留已有列表
    }
  }

  const openUpgrade = async () => {
    setUpgradeOpen(true)
    setPlansLoading(true)
    try {
      const data = await subscriptionApi.listPlans()
      setPlans(data.plans ?? [])
    } catch {
      setPlans([])
    } finally {
      setPlansLoading(false)
    }
  }

  const submitUpgrade = async (planKey: string) => {
    if (upgradingKey) return
    setUpgradingKey(planKey)
    try {
      await subscriptionApi.upgrade(planKey)
      toast.success(t('settings.plan.upgradeSuccess'))
      setUpgradeOpen(false)
      await load()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('settings.plan.upgradeFailed'))
    } finally {
      setUpgradingKey(null)
    }
  }

  const submitRecharge = async () => {
    const amount = Number(rechargeAmount)
    if (!Number.isFinite(amount) || amount <= 0 || recharging) return
    setRecharging(true)
    try {
      await subscriptionApi.recharge(amount)
      toast.success(t('settings.plan.rechargeSuccess'))
      setRechargeOpen(false)
      setRechargeAmount('')
      await load()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('settings.plan.rechargeFailed'))
    } finally {
      setRecharging(false)
    }
  }

  const resolvePlanName = (source: PlanCreditSource): string => {
    if (source.source === 'credits') return t('settings.plan.sourceCredits')
    const key = source.plan_name ? planNameKey(source.plan_name) : null
    if (key) return t(key)
    return source.plan_name || source.plan_key || t(SOURCE_LABEL_KEYS[source.source])
  }

  const planSources = summary?.sources.filter((item) => item.source !== 'credits') ?? []
  const currentPersonalPlanKey =
    summary?.sources.find((item) => item.source === 'personal')?.plan_key ?? null
  const currentPlanRank = currentPersonalPlanKey
    ? plans.find((plan) => plan.key === currentPersonalPlanKey)?.rank
    : undefined
  const candidatePlans = plans.filter((plan) => {
    if (plan.key === currentPersonalPlanKey) return false
    if (currentPlanRank !== undefined && plan.rank <= currentPlanRank) return false
    return true
  })
  const effectiveText = formatDateTime(summary?.effective_until, t('settings.plan.noExpiry'))
  const blockedText = summary?.block_reason === 'exhausted'
    ? t('settings.plan.blockedExhausted')
    : t('settings.plan.blockedNoCredit')

  return (
    <SettingsPanelShell titleKey="settings.plan.title" descriptionKey="settings.plan.description">
      {loading ? (
        <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" aria-hidden />
          {t('settings.plan.loading')}
        </div>
      ) : failed ? (
        <div className="flex flex-col items-start gap-3 py-8">
          <p className="text-sm text-muted-foreground">{t('settings.plan.loadFailed')}</p>
          <Button variant="outline" size="sm" onClick={() => void load()}>
            <RefreshCw className="size-4" aria-hidden />
            {t('settings.plan.retry')}
          </Button>
        </div>
      ) : summary ? (
        <div className="flex flex-col gap-5">
          {/* 当前套餐状态与有效期 */}
          <div className="rounded-lg border bg-card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <CreditCard className="size-4 text-muted-foreground" aria-hidden />
                <span className="text-sm font-medium">{t('settings.plan.statusLabel')}</span>
                <Badge variant={summary.subscription_status === 'active' ? 'secondary' : 'outline'}>
                  {summary.subscription_status === 'active'
                    ? t('settings.plan.statusActive')
                    : t('settings.plan.statusNone')}
                </Badge>
                {summary.plan_exempt && (
                  <Badge variant="secondary">{t('settings.plan.exempt')}</Badge>
                )}
              </div>
              <div className="flex items-center gap-2">
                <Button variant="outline" size="sm" onClick={() => void openUpgrade()}>
                  {t('settings.plan.upgrade')}
                </Button>
                <Button variant="outline" size="sm" onClick={() => setRechargeOpen(true)}>
                  <Wallet className="size-4" aria-hidden />
                  {t('settings.plan.recharge')}
                </Button>
              </div>
            </div>
            <div className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
              <div className="min-w-0">
                <span className="text-muted-foreground">{t('settings.plan.validUntil')}: </span>
                <span className="font-medium">{effectiveText}</span>
              </div>
              <div className="min-w-0">
                {planSources.length > 0 ? (
                  <span className="text-muted-foreground">
                    {planSources.map(resolvePlanName).join(' / ')}
                  </span>
                ) : (
                  <span className="text-muted-foreground">{t('settings.plan.statusNone')}</span>
                )}
              </div>
            </div>
            {summary.plan_exempt && (
              <p className="mt-3 rounded-md border border-primary/30 bg-primary/5 px-3 py-2 text-sm text-primary">
                {t('settings.plan.exemptHint')}
              </p>
            )}
            {!summary.can_chat && (
              <p className="mt-3 rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-sm text-destructive">
                {blockedText}
              </p>
            )}
          </div>

          {/* 总额度进度 */}
          <div className="rounded-lg border bg-card p-4">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm text-muted-foreground">{t('settings.plan.totalRemaining')}</span>
              <div className="flex items-center gap-2">
                <span className="text-2xl font-semibold tabular-nums">{formatCredits(summary.total_remaining)}</span>
                <Button
                  variant="outline"
                  size="sm"
                  className="cursor-pointer"
                  disabled={loading || refreshing}
                  aria-label={t('settings.plan.refresh')}
                  aria-busy={refreshing}
                  onClick={() => void handleRefresh()}
                >
                  <RefreshCw
                    className={cn('size-4', (loading || refreshing) && 'animate-spin')}
                    aria-hidden
                  />
                  {t('settings.plan.refresh')}
                </Button>
              </div>
            </div>
            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-muted">
              <div
                className="h-full rounded-full bg-primary transition-all"
                style={{
                  width: summary.total_granted > 0
                    ? `${Math.min(100, Math.round((summary.total_remaining / summary.total_granted) * 100))}%`
                    : '0%',
                }}
              />
            </div>
            <div className="mt-2 flex justify-between text-xs text-muted-foreground">
              <span>{t('settings.plan.totalGranted')}: {formatCredits(summary.total_granted)}</span>
              <span>{t('settings.plan.totalConsumed')}: {formatCredits(summary.total_consumed)}</span>
            </div>
          </div>

          {/* 额度来源 */}
          <div className="flex flex-col gap-2">
            <h3 className="text-sm font-medium">{t('settings.plan.sourcesTitle')}</h3>
            {summary.sources.length === 0 ? (
              <p className="rounded-lg border border-dashed px-3 py-4 text-sm text-muted-foreground">
                {t('settings.plan.noSources')}
              </p>
            ) : (
              <div className="grid gap-2 sm:grid-cols-2">
                {summary.sources.map((source, index) => (
                  <div
                    key={`${source.source}-${source.plan_key ?? index}`}
                    className="rounded-lg border bg-card p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-sm font-medium">{resolvePlanName(source)}</span>
                      <Badge variant={source.status === 'active' ? 'secondary' : 'outline'}>
                        {source.status === 'active'
                          ? t('settings.plan.sourceActive')
                          : t('settings.plan.sourceExhausted')}
                      </Badge>
                    </div>
                    <div className="mt-2 flex items-baseline gap-1">
                      <span className="text-lg font-semibold tabular-nums">{formatCredits(source.remaining)}</span>
                      <span className="text-xs text-muted-foreground">
                        {t('settings.plan.remaining')} / {formatCredits(source.granted)}
                      </span>
                    </div>
                    {source.valid_until && (
                      <p className="mt-1 text-xs text-muted-foreground">
                        {t('settings.plan.validUntil')}: {formatDateTime(source.valid_until, t('settings.plan.noExpiry'))}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* 积分流水 */}
          <div className="flex flex-col gap-2">
            <h3 className="text-sm font-medium">{t('settings.plan.ledgerTitle')}</h3>
            {!ledger || ledger.items.length === 0 ? (
              <p className="rounded-lg border border-dashed px-3 py-4 text-sm text-muted-foreground">
                {t('settings.plan.ledgerEmpty')}
              </p>
            ) : (
              <div className="overflow-hidden rounded-lg border">
                <ul className="divide-y">
                  {ledger.items.map((item, index) => (
                    <li
                      key={`${item.created_at ?? ''}-${index}`}
                      className="flex items-center justify-between gap-3 px-3 py-2 text-sm"
                    >
                      <div className="min-w-0">
                        <p className="truncate">
                          {REASON_KEYS[item.reason] ? t(REASON_KEYS[item.reason]) : item.reason}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {formatDateTime(item.created_at, '-')}
                          {' · '}
                          {DIRECTION_KEYS[item.direction]
                            ? t(DIRECTION_KEYS[item.direction])
                            : item.direction}
                        </p>
                      </div>
                      <span className="shrink-0 tabular-nums text-foreground">
                        {item.amount > 0 ? '+' : ''}{formatCredits(item.amount)}
                      </span>
                    </li>
                  ))}
                </ul>
                {ledger.items.length < ledger.total && (
                  <div className="border-t p-2">
                    <Button variant="ghost" size="sm" className="w-full" onClick={() => void loadMore()}>
                      {t('settings.plan.loadMore')}
                    </Button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      ) : null}

      {/* 升级弹窗 */}
      <Dialog open={upgradeOpen} onOpenChange={setUpgradeOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('settings.plan.upgradeTitle')}</DialogTitle>
            <DialogDescription>{t('settings.plan.upgradeDescription')}</DialogDescription>
          </DialogHeader>
          {plansLoading ? (
            <div className="flex items-center gap-2 py-4 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" aria-hidden />
              {t('settings.plan.loading')}
            </div>
          ) : candidatePlans.length === 0 ? (
            <p className="py-4 text-sm text-muted-foreground">{t('settings.plan.upgradeEmpty')}</p>
          ) : (
            <ul className="flex max-h-64 flex-col gap-2 overflow-y-auto">
              {candidatePlans.map((plan) => {
                const nameKey = planNameKey(plan.name)
                const descKey = planDescriptionKey(plan.name)
                return (
                  <li
                    key={plan.key}
                    className="flex items-center justify-between gap-3 rounded-md border px-3 py-2"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">
                        {nameKey ? t(nameKey) : plan.name}
                      </p>
                      <p className="truncate text-xs text-muted-foreground">
                        {descKey ? t(descKey) : plan.description}
                      </p>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={upgradingKey !== null}
                      onClick={() => void submitUpgrade(plan.key)}
                    >
                      {upgradingKey === plan.key
                        ? t('settings.plan.loading')
                        : t('settings.plan.selectPlan')}
                    </Button>
                  </li>
                )
              })}
            </ul>
          )}
        </DialogContent>
      </Dialog>

      {/* 充值弹窗 */}
      <Dialog open={rechargeOpen} onOpenChange={setRechargeOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('settings.plan.recharge')}</DialogTitle>
            <DialogDescription>{t('settings.plan.rechargeDescription')}</DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="credit-recharge-amount">{t('settings.plan.rechargeAmount')}</Label>
            <Input
              id="credit-recharge-amount"
              type="number"
              min={0.01}
              step={0.01}
              value={rechargeAmount}
              disabled={recharging}
              onChange={(event) => setRechargeAmount(event.target.value)}
            />
          </div>
          <DialogFooter>
            <Button variant="outline" disabled={recharging} onClick={() => setRechargeOpen(false)}>
              {t('settings.plan.cancel')}
            </Button>
            <Button
              disabled={!rechargeAmount || Number(rechargeAmount) <= 0 || recharging}
              onClick={() => void submitRecharge()}
            >
              {recharging && <Loader2 className="size-4 animate-spin" aria-hidden />}
              {t('settings.plan.rechargeConfirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </SettingsPanelShell>
  )
}
