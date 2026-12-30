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
import { Loader2, RefreshCw } from 'lucide-react'
import { toast } from 'sonner'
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
import { PanelPlanSummary } from '@/components/settings/panel-plan-summary'
import { subscriptionApi } from '@/lib/api'
import type {
  CreditLedgerData,
  PlanCreditsSummary,
  UserSubscriptionPlan,
} from '@/lib/api/types'
import { planDescriptionKey, planNameKey } from '@/lib/plan-labels'
import { deferTask } from '@/lib/ui/defer'
import { useI18n } from '@/i18n/provider'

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
        <PanelPlanSummary
          summary={summary}
          ledger={ledger}
          loading={loading}
          refreshing={refreshing}
          onRefresh={handleRefresh}
          onLoadMore={loadMore}
          onOpenUpgrade={() => void openUpgrade()}
          onOpenRecharge={() => setRechargeOpen(true)}
        />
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
