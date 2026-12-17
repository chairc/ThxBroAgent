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

import { useI18n } from '@/i18n/provider'
import { cn, formatFileSize } from '@/lib/utils'
import type { DriveUsageData } from '@/lib/api/types'

/**
 * 云空间用量条
 *
 * 配额为 0 表示不限；接近/超出配额时改变进度条颜色并给出提示。
 */
export function DriveQuotaBar({
  usage,
  className,
}: Readonly<{ usage: DriveUsageData | null; className?: string }>) {
  const { t } = useI18n()

  if (!usage) {
    return <div className={cn('h-2 w-40 rounded bg-muted', className)} />
  }

  const unlimited = usage.quota_bytes <= 0
  const percent = unlimited
    ? 0
    : Math.min(100, Math.round((usage.used_bytes / usage.quota_bytes) * 100))
  const exceeded = !unlimited && usage.used_bytes > usage.quota_bytes
  const nearLimit = !unlimited && !exceeded && percent >= 90

  return (
    <div className={cn('flex min-w-48 flex-col gap-1', className)}>
      <div className="flex items-center justify-between text-xs text-muted-foreground">
        <span>
          {unlimited
            ? t('library.quota.used', {
                used: formatFileSize(usage.used_bytes),
                total: t('library.common.unlimited'),
              })
            : t('library.quota.used', {
                used: formatFileSize(usage.used_bytes),
                total: formatFileSize(usage.quota_bytes),
              })}
        </span>
        <span>{t('library.quota.files', { count: usage.file_count })}</span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
        <div
          className={cn(
            'h-full rounded-full transition-all',
            exceeded ? 'bg-destructive' : nearLimit ? 'bg-warning-500' : 'bg-primary'
          )}
          style={{ width: unlimited ? '0%' : `${percent}%` }}
        />
      </div>
      {exceeded && (
        <p className="text-xs text-destructive">{t('library.quota.exceeded')}</p>
      )}
    </div>
  )
}
