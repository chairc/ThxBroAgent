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
 * 设置窗口(左下角齿轮入口)
 *
 * 双栏结构: 左栏为可搜索的分组导航(顶部输入框 + 放大镜图标), 右栏渲染选中项内容。
 * 未实现的条目在左栏置灰并标注「即将上线」, 不参与面板切换。
 */
import { useState } from 'react'
import type { CSSProperties } from 'react'
import { Search, X } from 'lucide-react'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { PanelAbout } from '@/components/settings/panel-about'
import { PanelAppearance } from '@/components/settings/panel-appearance'
import { PanelChatFlow } from '@/components/settings/panel-chat-flow'
import { PanelCustomModel } from '@/components/settings/panel-custom-model'
import { PanelGeneral } from '@/components/settings/panel-general'
import { PanelMemory } from '@/components/settings/panel-memory'
import { PanelOrganizations } from '@/components/settings/panel-organizations'
import { PanelPersonalization } from '@/components/settings/panel-personalization'
import { PanelPlan } from '@/components/settings/panel-plan'
import { PanelProfile } from '@/components/settings/panel-profile'
import { PanelShortcuts } from '@/components/settings/panel-shortcuts'
import {
  DEFAULT_SETTINGS_SECTION,
  filterSettingsNav,
  type SettingsSectionId,
} from '@/components/settings/settings-nav'

export type SettingsDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  /** 打开时默认选中的设置项(缺省为通用设置) */
  initialSection?: SettingsSectionId
}>

export function SettingsDialog({ open, onOpenChange, initialSection }: SettingsDialogProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const features = useUiFeatures()
  const [query, setQuery] = useState('')
  const [activeSection, setActiveSection] = useState<SettingsSectionId>(
    initialSection ?? DEFAULT_SETTINGS_SECTION
  )
  // 渲染期同步外部传入的默认面板(React 推荐的 props 变化调整 state 方式, 避免 effect 级联渲染)
  const [prevInitialSection, setPrevInitialSection] = useState(initialSection)
  if (initialSection !== prevInitialSection) {
    setPrevInitialSection(initialSection)
    if (initialSection) setActiveSection(initialSection)
  }
  const groups = filterSettingsNav(query, t).map((group) => ({
    ...group,
    items: group.items.filter(
      (item) => item.id !== 'plan' || features.credits_user_subscription
    ),
  })).filter((group) => group.items.length > 0)

  /** 右栏内容: 仅挂载当前面板(记忆面板因此只在被选中时请求数据) */
  const renderPanel = () => {
    switch (activeSection) {
      case 'general':
        return <PanelGeneral />
      case 'profile':
        return <PanelProfile onNavigate={() => onOpenChange(false)} />
      case 'organizations':
        return <PanelOrganizations />
      case 'plan':
        return features.credits_user_subscription ? <PanelPlan /> : null
      case 'appearance':
        return <PanelAppearance />
      case 'shortcuts':
        return <PanelShortcuts />
      case 'chatFlow':
        return <PanelChatFlow />
      case 'personalization':
        return <PanelPersonalization onNavigate={() => onOpenChange(false)} />
      case 'memory':
        return <PanelMemory />
      case 'customModel':
        return <PanelCustomModel />
      case 'about':
        return <PanelAbout />
      default:
        return null
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        showCloseButton={false}
        className="flex h-[min(85vh,40rem)] w-[min(94vw,56rem)] max-w-none flex-row items-stretch gap-0 overflow-hidden p-0 sm:max-w-none"
      >
        <DialogTitle className="sr-only">{t('settings.title')}</DialogTitle>
        <DialogDescription className="sr-only">{t('settings.description')}</DialogDescription>
        <DialogClose asChild>
          <button
            type="button"
            aria-label={t('settings.close')}
            title={t('settings.close')}
            className="absolute top-3 right-3 z-10 inline-flex size-8 items-center justify-center rounded-md text-muted-foreground transition-colors outline-none hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 cursor-pointer"
          >
            <X className="size-4" />
          </button>
        </DialogClose>

        <div className="flex min-h-0 min-w-0 flex-1">
          {/* 左栏: 搜索 + 分组导航 */}
          <aside className="flex w-36 shrink-0 flex-col border-r sm:w-60">
            <div className="relative p-3">
              <Search className="pointer-events-none absolute top-1/2 left-5 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder={t('settings.searchPlaceholder')}
                aria-label={t('settings.searchPlaceholder')}
                className="h-8 pl-9 text-sm"
              />
            </div>

            <nav className="min-h-0 flex-1 overflow-y-auto px-2 pb-3" aria-label={t('settings.title')}>
              {groups.length === 0 ? (
                <p
                  className={cn(
                    'px-2 py-4 text-xs text-muted-foreground',
                    motionEnabled && 'motion-fade-up'
                  )}
                >
                  {t('settings.searchEmpty')}
                </p>
              ) : (
                groups.map((group) => (
                  <div key={group.key} className="mb-3 last:mb-0">
                    <p className="px-2 py-1 text-xs font-medium tracking-wide text-muted-foreground/70">
                      {t(group.titleKey)}
                    </p>
                    <ul className="flex flex-col gap-0.5">
                      {group.items.map((item, itemIndex) => {
                        const Icon = item.icon
                        const comingSoon = Boolean(item.comingSoon)
                        const selected = activeSection === item.id

                        return (
                          <li
                            key={item.id}
                            className={motionEnabled ? 'motion-list-item' : undefined}
                            style={
                              motionEnabled
                                ? ({ '--motion-index': itemIndex } as CSSProperties)
                                : undefined
                            }
                          >
                            <button
                              type="button"
                              disabled={comingSoon}
                              aria-disabled={comingSoon || undefined}
                              aria-current={selected ? 'true' : undefined}
                              onClick={() => setActiveSection(item.id)}
                              className={cn(
                                'flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm transition-colors outline-none cursor-pointer motion-press',
                                'focus-visible:ring-2 focus-visible:ring-ring/50',
                                selected
                                  ? 'bg-sidebar-accent text-foreground'
                                  : 'text-muted-foreground hover:bg-muted hover:text-foreground',
                                comingSoon &&
                                  'cursor-not-allowed opacity-50 hover:bg-transparent hover:text-muted-foreground',
                              )}
                            >
                              <Icon className="size-4 shrink-0" />
                              <span className="min-w-0 flex-1 truncate">{t(item.labelKey)}</span>
                              {comingSoon && (
                                <span className="hidden shrink-0 rounded bg-muted px-1.5 py-0.5 text-xs text-muted-foreground sm:inline">
                                  {t('settings.soon')}
                                </span>
                              )}
                            </button>
                          </li>
                        )
                      })}
                    </ul>
                  </div>
                ))
              )}
            </nav>
          </aside>

          {/* 右栏: 选中项内容(切换面板时重新挂载以播放入场动效) */}
          <section
            key={activeSection}
            className={cn(
              'flex min-w-0 flex-1 flex-col overflow-y-auto',
              motionEnabled && 'motion-fade-up'
            )}
          >
            {renderPanel()}
          </section>
        </div>
      </DialogContent>
    </Dialog>
  )
}
