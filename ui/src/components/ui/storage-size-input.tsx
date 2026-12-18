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
 * 存储容量输入组件（数字输入框 + 单位下拉，1024 进制）
 *
 * 对外始终以字节（整数）作为 value/onChange，单位仅用于展示与换算；
 * 单位选项：B / KB / MB / GB / TB。
 */
import { useState } from 'react'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { cn } from '@/lib/utils'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'

export type StorageUnit = 'B' | 'KB' | 'MB' | 'GB' | 'TB'

export const STORAGE_UNIT_FACTORS: Record<StorageUnit, number> = {
  B: 1,
  KB: 1024,
  MB: 1024 ** 2,
  GB: 1024 ** 3,
  TB: 1024 ** 4,
}

const UNIT_ORDER: StorageUnit[] = ['B', 'KB', 'MB', 'GB', 'TB']

const UNIT_LABEL_KEYS: Record<StorageUnit, MessageKey> = {
  B: 'admin.identity.plans.storageUnitBytes',
  KB: 'admin.identity.plans.storageUnitKB',
  MB: 'admin.identity.plans.storageUnitMB',
  GB: 'admin.identity.plans.storageUnitGB',
  TB: 'admin.identity.plans.storageUnitTB',
}

/** 把字节数格式化为指定单位下的文本（最多两位小数，去除尾随 0） */
export function bytesToUnitText(bytes: number, unit: StorageUnit): string {
  const factor = STORAGE_UNIT_FACTORS[unit]
  const value = Math.round((bytes / factor) * 100) / 100
  return String(value)
}

/** 按当前字节数挑选最合适的默认展示单位 */
export function detectStorageUnit(bytes: number): StorageUnit {
  if (!Number.isFinite(bytes) || bytes <= 0) return 'GB'
  let chosen: StorageUnit = 'B'
  for (const unit of UNIT_ORDER) {
    if (bytes >= STORAGE_UNIT_FACTORS[unit] && bytes % STORAGE_UNIT_FACTORS[unit] === 0) {
      chosen = unit
    }
  }
  return chosen
}

export type StorageSizeInputProps = Readonly<{
  /** 字节数（禁止传原始大数字输入框，由本组件做单位换算） */
  value: number
  onChange: (bytes: number) => void
  /** 无障碍标签 */
  ariaLabel?: string
  id?: string
  disabled?: boolean
  className?: string
}>

export function StorageSizeInput({
  value,
  onChange,
  ariaLabel,
  id,
  disabled,
  className,
}: StorageSizeInputProps) {
  const { t } = useI18n()
  const [unit, setUnit] = useState<StorageUnit>(() => detectStorageUnit(value))
  const [text, setText] = useState<string>(() => bytesToUnitText(value, detectStorageUnit(value)))
  const [lastValue, setLastValue] = useState(value)

  // 外部 value 变化（如异步加载/切换计划/重置草稿）时同步单位与展示文本
  if (value !== lastValue) {
    const nextUnit = detectStorageUnit(value)
    setLastValue(value)
    setUnit(nextUnit)
    setText(bytesToUnitText(value, nextUnit))
  }

  const emit = (raw: string, nextUnit: StorageUnit) => {
    const parsed = Number(raw)
    if (!Number.isFinite(parsed) || parsed < 0 || raw.trim() === '') {
      return
    }
    const bytes = Math.round(parsed * STORAGE_UNIT_FACTORS[nextUnit])
    setLastValue(bytes)
    onChange(bytes)
  }

  const handleTextChange = (next: string) => {
    setText(next)
    emit(next, unit)
  }

  const handleUnitChange = (next: StorageUnit) => {
    setUnit(next)
    const parsed = Number(text)
    if (Number.isFinite(parsed) && text.trim() !== '') {
      setText(bytesToUnitText(parsed * STORAGE_UNIT_FACTORS[unit], next))
    } else {
      setText(bytesToUnitText(value, next))
    }
  }

  return (
    <div className={cn('flex items-center gap-1', className)}>
      <Input
        id={id}
        type="number"
        min={0}
        step="any"
        className="h-7 w-24 text-xs"
        value={text}
        aria-label={ariaLabel}
        disabled={disabled}
        onChange={(event) => handleTextChange(event.target.value)}
      />
      <Select
        value={unit}
        onValueChange={(next) => handleUnitChange(next as StorageUnit)}
      >
        <SelectTrigger
          className="h-7 w-[4.5rem] text-xs"
          ariaLabel={ariaLabel ? `${ariaLabel} (${t('admin.identity.plans.storageUnit')})` : t('admin.identity.plans.storageUnit')}
        >
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {UNIT_ORDER.map((item) => (
            <SelectItem key={item} value={item}>
              {t(UNIT_LABEL_KEYS[item])}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  )
}
