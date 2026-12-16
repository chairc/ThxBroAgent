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

import { useEffect, useMemo, useState } from 'react'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import {
  Bot,
  Blocks,
  ChevronRight,
  Database,
  FileText,
  Settings2,
  Sparkles,
  Users,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { CollapsibleBlock } from '@/components/chat/collapsible-block'
import { HoverScrollText } from '@/components/ui/hover-scroll-text'
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSub,
  SidebarMenuSubButton,
  SidebarMenuSubItem,
} from '@/components/ui/sidebar'
import { useI18n } from '@/i18n/provider'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { useAuth } from '@/providers/auth-provider'
import { cn } from '@/lib/utils'
import {
  parseAdminView,
  resolveAdminView,
  visibleAdminGroups,
  type AdminGroupKey,
  type AdminViewKey,
} from './admin-navigation'

/** 大类图标(导航模型保持纯函数, 图标只在渲染层映射) */
const GROUP_ICONS: Record<AdminGroupKey, LucideIcon> = {
  users: Users,
  skills: Sparkles,
  bots: Bot,
  capability: Blocks,
  content: FileText,
  assets: Database,
  platform: Settings2,
}

/**
 * 管理台左侧导航树
 *
 * 一级为大类, 二级为大类内成员视图(取值即地址栏 `?tab=`):
 * - 单成员大类父项即叶子, 点击直接切换视图;
 * - 多成员大类父项只负责展开/收起, 子项负责导航;
 * - 当前视图由 URL 唯一驱动, 切换写入 `replace` 以避免污染浏览历史;
 * - 当前视图所属大类默认展开, URL 变化时自动补展开。
 *
 * 可见性沿用 `visibleAdminGroups`(页面权限码 + 资料库开关过滤)。
 * 组件内使用 `useSearchParams`, 调用方必须提供 Suspense 边界。
 */
export function AdminNavTree() {
  const { t } = useI18n()
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()
  const { can, isOrgManager } = useAuth()
  const libraryEnabled = useUiFeatures().library

  const groups = useMemo(
    () => visibleAdminGroups({ isOrgManager, libraryEnabled, can }),
    [isOrgManager, libraryEnabled, can]
  )
  const view = resolveAdminView(parseAdminView(searchParams.get('tab')), groups)
  const activeGroupKey = groups.find((group) =>
    group.views.some((item) => item.value === view)
  )?.key

  const [expandedGroups, setExpandedGroups] = useState<Set<AdminGroupKey>>(
    () => new Set(activeGroupKey ? [activeGroupKey] : [])
  )

  // 直接通过 URL / 前进后退切换视图时, 保证目标大类可见
  useEffect(() => {
    if (!activeGroupKey) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 跟随 URL 展开目标大类属于外部事实源同步
    setExpandedGroups((prev) =>
      prev.has(activeGroupKey) ? prev : new Set(prev).add(activeGroupKey)
    )
  }, [activeGroupKey])

  /** 切换成员视图: 以 `?tab=` 为唯一事实源, 用 replace 避免每次切换都留下历史记录 */
  const handleSelect = (next: AdminViewKey) => {
    if (next === view) return
    router.replace(`${pathname}?tab=${next}`, { scroll: false })
  }

  /** 展开 / 收起大类 */
  const handleToggleGroup = (key: AdminGroupKey) => {
    setExpandedGroups((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  return (
    <nav aria-label={t('admin.system.panel.navAria')} className="flex min-h-0 flex-col">
      <SidebarMenu className="gap-0.5">
        {groups.map((group) => {
          const Icon = GROUP_ICONS[group.key]
          const isActive = group.key === activeGroupKey
          const label = t(group.labelKey)

          // 单成员大类: 父项即叶子, 避免出现「用户管理 → 用户管理」的重复层级
          if (group.views.length === 1) {
            const onlyView = group.views[0]
            return (
              <SidebarMenuItem key={group.key}>
                <SidebarMenuButton
                  isActive={isActive}
                  title={label}
                  className="cursor-pointer"
                  onClick={() => handleSelect(onlyView.value)}
                >
                  <Icon />
                  <HoverScrollText text={label} className="min-w-0 flex-1 text-left" />
                </SidebarMenuButton>
              </SidebarMenuItem>
            )
          }

          const expanded = expandedGroups.has(group.key)
          return (
            <SidebarMenuItem key={group.key}>
              <SidebarMenuButton
                isActive={isActive}
                aria-expanded={expanded}
                aria-controls={`admin-nav-sub-${group.key}`}
                aria-label={
                  expanded
                    ? t('admin.system.panel.collapseGroup', { group: label })
                    : t('admin.system.panel.expandGroup', { group: label })
                }
                title={label}
                className="cursor-pointer"
                onClick={() => handleToggleGroup(group.key)}
              >
                <Icon />
                <HoverScrollText text={label} className="min-w-0 flex-1 text-left" />
                <ChevronRight
                  className={cn(
                    'ml-auto shrink-0 text-muted-foreground transition-transform',
                    expanded && 'rotate-90'
                  )}
                />
              </SidebarMenuButton>
              <CollapsibleBlock expanded={expanded}>
                <SidebarMenuSub id={`admin-nav-sub-${group.key}`}>
                  {group.views.map((item) => {
                    const isCurrent = item.value === view
                    return (
                      <SidebarMenuSubItem key={item.value}>
                        <SidebarMenuSubButton
                          asChild
                          isActive={isCurrent}
                          aria-current={isCurrent ? 'page' : undefined}
                        >
                          <button
                            type="button"
                            title={t(item.labelKey)}
                            onClick={() => handleSelect(item.value)}
                            className="w-full cursor-pointer text-left"
                          >
                            <HoverScrollText
                              text={t(item.labelKey)}
                              className="min-w-0 flex-1 text-left"
                            />
                          </button>
                        </SidebarMenuSubButton>
                      </SidebarMenuSubItem>
                    )
                  })}
                </SidebarMenuSub>
              </CollapsibleBlock>
            </SidebarMenuItem>
          )
        })}
      </SidebarMenu>
    </nav>
  )
}
