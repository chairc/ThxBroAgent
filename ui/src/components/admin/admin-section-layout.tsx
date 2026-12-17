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

import { useEffect, useRef, type ReactNode } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useHorizontalOverflow } from '@/hooks/use-horizontal-overflow'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { playContentEnter } from '@/lib/ui/motion-transition'
import { cn } from '@/lib/utils'

/** 左侧分类标签项 */
export type AdminSectionTab<T extends string> = {
  value: T
  label: string
  /** 右侧内容区标题下方的说明文案 */
  hint?: string
  icon: LucideIcon
}

type AdminSectionLayoutProps<T extends string> = {
  /** 左侧标签导航的可访问名称 */
  ariaLabel: string
  tabs: AdminSectionTab<T>[]
  value: T
  onChange: (value: T) => void
  /** 右侧标题行右侧的操作按钮 */
  actions?: ReactNode
  children: ReactNode
}

/**
 * 管理端「左侧分类 + 右侧内容」统一布局
 *
 * 供服务管理、技能管理、内容审核、通用配置共用, 均占满内容区高度:
 * 左侧标签栏与右侧标题固定, 仅右侧分类内容内部滚动, 保证各页面的
 * 侧栏宽度、按钮尺寸、间距与起始位置完全一致。
 *
 * 响应式: 小屏(移动端)标签栏移到内容上方并横向排列, 按钮宽度跟随文字长度,
 * 内容溢出时两侧出现可点击的左右滚动按钮; md 以上恢复纵向侧栏, 超长标签以省略号收尾。
 */
export function AdminSectionLayout<T extends string>({
  ariaLabel,
  tabs,
  value,
  onChange,
  actions,
  children,
}: AdminSectionLayoutProps<T>) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const { scrollRef, overflowing, canScrollLeft, canScrollRight, scrollBy } =
    useHorizontalOverflow<HTMLElement>(tabs.length)
  const active = tabs.find((tab) => tab.value === value) ?? tabs[0]
  /** 右侧内容区(标题 + 内容): 标签切换时整块重挂载并播放入场过渡 */
  const contentRef = useRef<HTMLDivElement>(null)
  /** 上一次标签取值: 首次挂载不播放, 只在真正切换时触发 */
  const previousValueRef = useRef(value)

  // 标签切换动效: 与左侧树 → 内容区共用同一入场过渡, 保持模块内动效一致
  useEffect(() => {
    if (previousValueRef.current === value) return
    previousValueRef.current = value
    if (!motionEnabled) return
    playContentEnter(contentRef.current)
  }, [value, motionEnabled])

  const scrollButtonClass =
    'inline-flex size-7 shrink-0 cursor-pointer items-center justify-center rounded-full border border-border bg-background text-muted-foreground shadow-sm transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-40 md:hidden'

  return (
    <div className="flex h-full min-h-0 flex-col gap-4 md:flex-row md:items-stretch md:gap-6">
      {/* 标签栏: 移动端置顶横向滚动(溢出时两侧给滚动按钮), md 以上为左侧竖向标签 */}
      <div className="flex min-w-0 shrink-0 items-center gap-1 md:block md:w-40 md:shrink-0">
        {overflowing && (
          <button
            type="button"
            aria-label={t('ui.segmented.scrollLeft')}
            title={t('ui.segmented.scrollLeft')}
            disabled={!canScrollLeft}
            onClick={() => scrollBy('left')}
            className={scrollButtonClass}
          >
            <ChevronLeft className="size-4" />
          </button>
        )}

        <nav
          ref={scrollRef}
          aria-label={ariaLabel}
          className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto scrollbar-hide md:w-full md:flex-none md:flex-col md:overflow-visible"
        >
          {tabs.map((tab) => {
            const Icon = tab.icon
            const isActive = tab.value === value
            return (
              <button
                key={tab.value}
                type="button"
                onClick={() => onChange(tab.value)}
                aria-current={isActive ? 'page' : undefined}
                title={tab.label}
                className={cn(
                  'flex min-w-0 shrink-0 items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-left text-sm transition-colors cursor-pointer md:w-full',
                  isActive
                    ? 'bg-muted font-medium text-foreground'
                    : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground'
                )}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {/* 标签用静态文本而非跑马灯: 英文长标签悬停滚动会随鼠标移入移出反复起停,
                    呈现"抽搐"; 窄屏保持自然宽度, 桌面端超出以省略号收尾并由按钮 title 显示全称 */}
                <span className="min-w-0 truncate text-left md:flex-1">
                  {tab.label}
                </span>
              </button>
            )
          })}
        </nav>

        {overflowing && (
          <button
            type="button"
            aria-label={t('ui.segmented.scrollRight')}
            title={t('ui.segmented.scrollRight')}
            disabled={!canScrollRight}
            onClick={() => scrollBy('right')}
            className={scrollButtonClass}
          >
            <ChevronRight className="size-4" />
          </button>
        )}
      </div>

      {/* 右侧内容: 标签切换时整块重挂载并入场, 分类内容区内滚动 */}
      <div key={value} ref={contentRef} className="flex min-h-0 min-w-0 flex-1 flex-col gap-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-medium">{active.label}</h3>
            {active.hint && <p className="mt-0.5 text-xs text-muted-foreground">{active.hint}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </div>
        {children}
      </div>
    </div>
  )
}
