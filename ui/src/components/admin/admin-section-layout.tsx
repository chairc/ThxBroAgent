'use client'

import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import { HoverScrollText } from '@/components/ui/hover-scroll-text'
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
 * 供服务管理、技能管理、通用配置共用, 三者均占满内容区高度:
 * 左侧标签栏与右侧标题固定, 仅右侧分类内容内部滚动, 保证三个页面的
 * 侧栏宽度、按钮尺寸、间距与起始位置完全一致;
 * 小屏下标签横向滚动, md 以上恢复纵向导航。
 */
export function AdminSectionLayout<T extends string>({
  ariaLabel,
  tabs,
  value,
  onChange,
  actions,
  children,
}: AdminSectionLayoutProps<T>) {
  const active = tabs.find((tab) => tab.value === value) ?? tabs[0]

  return (
    <div className="flex h-full min-h-0 flex-col gap-4 md:flex-row md:items-stretch md:gap-6">
      {/* 左侧竖向标签: 点击切换右侧内容 */}
      <nav
        aria-label={ariaLabel}
        className="flex shrink-0 gap-1 overflow-x-auto md:w-40 md:flex-col md:overflow-visible"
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
              className={cn(
                'flex min-w-0 items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-sm transition-colors cursor-pointer md:w-full',
                isActive
                  ? 'bg-muted font-medium text-foreground'
                  : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground'
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <HoverScrollText text={tab.label} className="min-w-0 md:flex-1" />
            </button>
          )
        })}
      </nav>

      {/* 右侧内容: 标题 + 操作按钮固定, 分类内容区内滚动 */}
      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-4">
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
