'use client'

import * as React from 'react'
import { Loader2 } from 'lucide-react'

import { cn } from '@/lib/utils'
import { useI18n } from '@/i18n/provider'

export interface RefreshableContentProps extends React.HTMLAttributes<HTMLDivElement> {
  /** 是否处于刷新中: true 时降低内容透明度并在中央显示加载圈 */
  refreshing: boolean
  /** 内容层附加样式(滚动区可在此声明 overflow-y-auto) */
  contentClassName?: string
}

/**
 * 可刷新内容区
 *
 * 刷新按钮点击后, 需要更新的内容区域同步给出反馈:
 * 内容降低透明度并暂时禁用交互, 中央显示加载圈, 避免用户操作到旧数据。
 * 加载圈与内容层同级绝对定位, 不随内部滚动区滚走。
 */
export function RefreshableContent({
  refreshing,
  className,
  contentClassName,
  children,
  ...props
}: RefreshableContentProps) {
  const { t } = useI18n()
  return (
    <div
      aria-busy={refreshing}
      className={cn('relative', className)}
      {...props}
    >
      <div
        className={cn(
          'transition-opacity duration-200',
          refreshing && 'pointer-events-none opacity-50',
          contentClassName,
        )}
      >
        {children}
      </div>

      {refreshing && (
        <div
          role="status"
          aria-live="polite"
          className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center"
        >
          <span className="flex size-10 items-center justify-center rounded-full border border-border bg-background/90 shadow-sm">
            <Loader2 className="size-5 animate-spin text-primary motion-reduce:animate-none" />
          </span>
          <span className="sr-only">{t('ui.refreshing')}</span>
        </div>
      )}
    </div>
  )
}
