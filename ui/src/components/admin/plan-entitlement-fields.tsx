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
 * 计划权益字段渲染（i18n 标签 + 类型化控件）
 *
 * - storage.bytes：数字 + 单位（StorageSizeInput），回写字节字符串
 * - models.tier：下拉选择（basic/standard/advanced/premium）
 * - 其他：沿用文本输入（布尔/数字由父级按原始类型回写）
 */
import { Input } from '@/components/ui/input'
import { StorageSizeInput } from '@/components/ui/storage-size-input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  MODEL_TIER_VALUES,
  entitlementLabelKey,
  modelTierLabelKey,
} from '@/lib/plan-labels'
import { useI18n } from '@/i18n/provider'

export type PlanEntitlementFieldProps = Readonly<{
  entitlementKey: string
  /** 草稿值（字符串形式，与父级 drafts 一致） */
  value: string
  /** 原始类型（决定控件形态） */
  originalValue: unknown
  onChange: (next: string) => void
}>

export function PlanEntitlementField({
  entitlementKey,
  value,
  originalValue,
  onChange,
}: PlanEntitlementFieldProps) {
  const { t } = useI18n()
  const labelKey = entitlementLabelKey(entitlementKey)
  const label = labelKey ? t(labelKey) : entitlementKey

  if (entitlementKey === 'storage.bytes') {
    const bytes = Number(value)
    return (
      <div className="flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">{label}</span>
        <StorageSizeInput
          ariaLabel={label}
          value={Number.isFinite(bytes) && bytes >= 0 ? bytes : 0}
          onChange={(nextBytes) => onChange(String(nextBytes))}
        />
      </div>
    )
  }

  if (entitlementKey === 'models.tier') {
    const options = [...MODEL_TIER_VALUES] as string[]
    if (value && !options.includes(value)) options.push(value)
    return (
      <div className="flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">{label}</span>
        <Select value={value || options[0]} onValueChange={onChange}>
          <SelectTrigger className="h-7 w-[7.5rem] text-xs" ariaLabel={label}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {options.map((tier) => {
              const key = modelTierLabelKey(tier)
              return (
                <SelectItem key={tier} value={tier}>
                  {key ? t(key) : tier}
                </SelectItem>
              )
            })}
          </SelectContent>
        </Select>
      </div>
    )
  }

  return (
    <div className="flex items-center gap-2">
      <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">{label}</span>
      <Input
        className="h-7 w-24 text-xs"
        value={value}
        aria-label={label}
        onChange={(event) => onChange(event.target.value)}
        data-entitlement-type={typeof originalValue}
      />
    </div>
  )
}
