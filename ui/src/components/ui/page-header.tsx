import * as React from 'react'

import { SidebarTrigger, HEADER_SIDEBAR_TRIGGER_CLASS } from '@/components/ui/sidebar'
import { cn } from '@/lib/utils'

export type PageHeaderProps = Readonly<{
  /** 页面主标题 */
  title: string
  /** 标题下的一句话说明 */
  description?: React.ReactNode
  /** 标题行右侧附加内容(如角色标记、操作按钮) */
  actions?: React.ReactNode
  className?: string
}>

/**
 * 一级页面统一标题区
 *
 * 统一侧边栏开关、标题字号、描述间距与底部分隔线,
 * 避免各管理页各自维护一套 padding/边框导致视觉高度不一致。
 */
export function PageHeader({ title, description, actions, className }: PageHeaderProps) {
  return (
    <header className={cn('shrink-0 border-b bg-background px-4 py-4', className)}>
      <div className="flex min-h-7 items-center gap-2">
        <SidebarTrigger className={HEADER_SIDEBAR_TRIGGER_CLASS} />
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {actions}
      </div>
      {description && (
        <p className="mt-0.5 text-sm text-muted-foreground">{description}</p>
      )}
    </header>
  )
}
