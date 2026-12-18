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
 * 积分换算配置弹窗
 *
 * 全局默认换算率、模型倍率、功能倍率与缓存 token 权重（全量保存）。
 */
import { useCallback, useEffect, useState } from 'react'
import { Loader2 } from 'lucide-react'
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
import { Textarea } from '@/components/ui/textarea'
import { adminApi } from '@/lib/api'
import { deferTask } from '@/lib/ui/defer'
import { useI18n } from '@/i18n/provider'

/** 解析 `key=value` 行格式为数字映射；非法行返回 null */
function parseMultipliers(raw: string): Record<string, number> | null {
  const result: Record<string, number> = {}
  for (const line of raw.split('\n')) {
    const trimmed = line.trim()
    if (!trimmed) continue
    const index = trimmed.indexOf('=')
    if (index <= 0) return null
    const key = trimmed.slice(0, index).trim()
    const value = Number(trimmed.slice(index + 1).trim())
    if (!key || !Number.isFinite(value) || value <= 0) return null
    result[key] = value
  }
  return result
}

/** 数字映射格式化为 `key=value` 行文本 */
function formatMultipliers(mapping: Record<string, number>): string {
  return Object.entries(mapping)
    .map(([key, value]) => `${key}=${value}`)
    .join('\n')
}

export type CreditPricingDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
}>

export function CreditPricingDialog({ open, onOpenChange }: CreditPricingDialogProps) {
  const { t } = useI18n()
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [rate, setRate] = useState('1000')
  const [weight, setWeight] = useState('1')
  const [modelText, setModelText] = useState('')
  const [featureText, setFeatureText] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const pricing = await adminApi.getCreditPricing()
      setRate(String(pricing.default_token_rate))
      setWeight(String(pricing.cached_token_weight))
      setModelText(formatMultipliers(pricing.model_multipliers ?? {}))
      setFeatureText(formatMultipliers(pricing.feature_multipliers ?? {}))
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.plans.pricingSaveFailed'))
    } finally {
      setLoading(false)
    }
  }, [t])

  useEffect(() => {
    if (!open) return
    deferTask(() => void load())
  }, [open, load])

  const submit = async () => {
    const defaultRate = Number(rate)
    const cachedWeight = Number(weight)
    const modelMultipliers = parseMultipliers(modelText)
    const featureMultipliers = parseMultipliers(featureText)
    if (
      !Number.isInteger(defaultRate) || defaultRate < 1
      || !Number.isFinite(cachedWeight) || cachedWeight < 0 || cachedWeight > 1
      || modelMultipliers === null || featureMultipliers === null
    ) {
      toast.error(t('admin.identity.plans.pricingSaveFailed'))
      return
    }
    setSaving(true)
    try {
      await adminApi.updateCreditPricing({
        default_token_rate: defaultRate,
        cached_token_weight: cachedWeight,
        model_multipliers: modelMultipliers,
        feature_multipliers: featureMultipliers,
      })
      toast.success(t('admin.identity.plans.pricingSaveSuccess'))
      onOpenChange(false)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.plans.pricingSaveFailed'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('admin.identity.plans.creditsPricing')}</DialogTitle>
          <DialogDescription>{t('admin.identity.plans.pricingHint')}</DialogDescription>
        </DialogHeader>
        {loading ? (
          <div className="flex items-center gap-2 py-6 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" aria-hidden />
            {t('admin.identity.loading')}
          </div>
        ) : (
          <div className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="credit-default-rate">{t('admin.identity.plans.defaultTokenRate')}</Label>
              <Input
                id="credit-default-rate"
                type="number"
                min={1}
                value={rate}
                onChange={(event) => setRate(event.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="credit-cached-weight">{t('admin.identity.plans.cachedTokenWeight')}</Label>
              <Input
                id="credit-cached-weight"
                type="number"
                min={0}
                max={1}
                step="0.05"
                value={weight}
                onChange={(event) => setWeight(event.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="credit-model-multipliers">{t('admin.identity.plans.modelMultipliers')}</Label>
              <Textarea
                id="credit-model-multipliers"
                rows={3}
                className="font-mono text-xs"
                value={modelText}
                onChange={(event) => setModelText(event.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="credit-feature-multipliers">{t('admin.identity.plans.featureMultipliers')}</Label>
              <Textarea
                id="credit-feature-multipliers"
                rows={3}
                className="font-mono text-xs"
                value={featureText}
                onChange={(event) => setFeatureText(event.target.value)}
              />
            </div>
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('admin.identity.cancel')}
          </Button>
          <Button disabled={loading || saving} onClick={() => void submit()}>
            {saving ? t('admin.identity.saving') : t('admin.identity.plans.pricingSave')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
