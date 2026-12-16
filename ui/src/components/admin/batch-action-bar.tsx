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

import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useI18n } from '@/i18n/provider'

/**
 * 批量操作条
 *
 * 仅在存在选中项时渲染，展示选中数量与操作按钮；
 * 所有批量动作的二次确认由调用方负责。
 */
export function BatchActionBar({
  count,
  onClear,
  children,
}: {
  count: number
  onClear: () => void
  children: React.ReactNode
}) {
  const { t } = useI18n()
  if (count === 0) return null

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-md border border-primary/30 bg-primary/5 px-3 py-2">
      <span className="text-xs font-medium text-primary">
        {t('admin.identity.batch.selected', { count })}
      </span>
      <div className="flex flex-wrap items-center gap-1.5">{children}</div>
      <Button
        variant="ghost"
        size="sm"
        className="ml-auto h-7 cursor-pointer text-xs"
        onClick={onClear}
        aria-label={t('admin.identity.batch.clear')}
      >
        <X className="mr-1 h-3.5 w-3.5" />
        {t('admin.identity.batch.clear')}
      </Button>
    </div>
  )
}
