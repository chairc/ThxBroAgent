'use client'

import * as React from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'

import { cn } from '@/lib/utils'
import { useI18n } from '@/i18n/provider'

export interface SegmentedControlOption<T extends string> {
  value: T
  label: React.ReactNode
}

export type SegmentedControlProps<T extends string> = Readonly<{
  options: readonly SegmentedControlOption<T>[]
  value: T
  onChange: (value: T) => void
  /** 分段控件的可访问名称, 如"系统管理视图" */
  ariaLabel: string
  className?: string
}>

/**
 * 分段切换控件(视图切换)
 *
 * 统一管理页的视图切换样式:
 * - 移动端选项超宽时横向滚动, 两侧显示可点击的小箭头提示还有内容;
 * - 桌面端窄窗口时自动换行, 避免按钮被截断;
 * - 内容未溢出时背景框贴合按钮宽度, 不占满整行;
 * - 补齐键盘焦点环与 aria-pressed 状态。
 */
export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  ariaLabel,
  className,
}: SegmentedControlProps<T>) {
  const { t } = useI18n()
  const scrollRef = React.useRef<HTMLDivElement>(null)
  const [overflowing, setOverflowing] = React.useState(false)
  const [canScrollLeft, setCanScrollLeft] = React.useState(false)
  const [canScrollRight, setCanScrollRight] = React.useState(false)

  const updateScrollState = React.useCallback(() => {
    const el = scrollRef.current
    if (!el) return
    const maxScrollLeft = el.scrollWidth - el.clientWidth
    const nextOverflowing = maxScrollLeft > 1
    setOverflowing(nextOverflowing)
    setCanScrollLeft(nextOverflowing && el.scrollLeft > 1)
    setCanScrollRight(nextOverflowing && el.scrollLeft < maxScrollLeft - 1)
  }, [])

  React.useEffect(() => {
    const el = scrollRef.current
    if (!el) return

    // 首帧布局完成后再测量, 避免在 effect 内同步 setState
    const raf = requestAnimationFrame(updateScrollState)
    el.addEventListener('scroll', updateScrollState, { passive: true })
    window.addEventListener('resize', updateScrollState)

    const observer =
      typeof ResizeObserver !== 'undefined' ? new ResizeObserver(updateScrollState) : null
    observer?.observe(el)

    return () => {
      cancelAnimationFrame(raf)
      el.removeEventListener('scroll', updateScrollState)
      window.removeEventListener('resize', updateScrollState)
      observer?.disconnect()
    }
  }, [updateScrollState, options.length])

  const handleScrollBy = (direction: 'left' | 'right') => {
    const el = scrollRef.current
    if (!el) return
    const distance = Math.max(120, el.clientWidth * 0.6)
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    el.scrollBy({
      left: direction === 'left' ? -distance : distance,
      behavior: reduceMotion ? 'auto' : 'smooth',
    })
  }

  const scrollButtonClass =
    'inline-flex size-7 shrink-0 cursor-pointer items-center justify-center rounded-full border border-border bg-background text-muted-foreground shadow-sm transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-40 md:hidden'

  return (
    <div
      className={cn(
        'flex max-w-full items-center gap-1',
        overflowing ? 'w-full md:w-fit' : 'w-fit',
        className,
      )}
    >
      {overflowing && (
        <button
          type="button"
          aria-label={t('ui.segmented.scrollLeft')}
          title={t('ui.segmented.scrollLeft')}
          disabled={!canScrollLeft}
          onClick={() => handleScrollBy('left')}
          className={scrollButtonClass}
        >
          <ChevronLeft className="size-4" />
        </button>
      )}

      <div
        ref={scrollRef}
        role="group"
        aria-label={ariaLabel}
        className={cn(
          'flex min-w-0 flex-nowrap items-center gap-x-0.5 gap-y-1 rounded-lg border bg-muted p-0.5 scrollbar-hide',
          overflowing ? 'flex-1 overflow-x-auto' : 'w-fit max-w-full overflow-x-auto',
          'md:w-fit md:flex-none md:flex-wrap md:overflow-visible',
        )}
      >
        {options.map((option) => {
          const selected = option.value === value
          return (
            <button
              key={option.value}
              type="button"
              aria-pressed={selected}
              onClick={() => onChange(option.value)}
              className={cn(
                'shrink-0 cursor-pointer rounded-md px-4 py-1.5 text-sm transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50',
                selected
                  ? 'bg-background font-medium text-foreground shadow-sm'
                  : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {option.label}
            </button>
          )
        })}
      </div>

      {overflowing && (
        <button
          type="button"
          aria-label={t('ui.segmented.scrollRight')}
          title={t('ui.segmented.scrollRight')}
          disabled={!canScrollRight}
          onClick={() => handleScrollBy('right')}
          className={scrollButtonClass}
        >
          <ChevronRight className="size-4" />
        </button>
      )}
    </div>
  )
}
