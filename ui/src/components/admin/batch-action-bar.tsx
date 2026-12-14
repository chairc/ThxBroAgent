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
