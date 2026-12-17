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

import { Monitor, Moon, Sun } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useTheme } from 'next-themes'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { MotionToggle } from '@/components/toggles/motion-toggle'
import { useHydrated } from '@/hooks/use-hydrated'
import { useThemeTransition } from '@/hooks/use-theme-transition'
import { useThemeStyleTransition } from '@/hooks/use-theme-style'
import { useMotion } from '@/providers/motion-provider'
import { useThemeStyle } from '@/providers/theme-style-provider'
import { DEFAULT_THEME_ID, THEME_REGISTRY, normalizeThemeId } from '@/lib/ui/theme-registry'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'

/** 主题三态: 跟随系统 / 浅色 / 深色 */
type ThemeMode = 'system' | 'light' | 'dark'

/** 三态选项(顺序即菜单展示顺序, 跟随系统置首作为默认项) */
const THEME_OPTIONS: { value: ThemeMode; labelKey: MessageKey; Icon: LucideIcon }[] = [
  { value: 'system', labelKey: 'nav.theme.followSystem', Icon: Monitor },
  { value: 'light', labelKey: 'nav.theme.light', Icon: Sun },
  { value: 'dark', labelKey: 'nav.theme.dark', Icon: Moon },
]

/** 读取当前生效主题(水合前 theme 为 undefined, 固定按 system 解析) */
function useCurrentThemeMode(): ThemeMode {
  const { theme } = useTheme()
  const mounted = useHydrated()
  return mounted ? ((theme as ThemeMode) ?? 'system') : 'system'
}

/**
 * 主题三态选项(radio 列表, 不含外层菜单)
 *
 * 供右上角主题按钮的菜单与左侧面板「外观设置」栏目共用,
 * 避免两处各自维护选项顺序、图标映射与选中态解析逻辑。
 * 切换走 useThemeTransition, 动效开启时以交叉淡化换肤。
 */
export function ThemeModeMenuItems() {
  const setTheme = useThemeTransition()
  const current = useCurrentThemeMode()
  const { t } = useI18n()

  return (
    <DropdownMenuRadioGroup value={current} onValueChange={setTheme}>
      {THEME_OPTIONS.map(({ value, labelKey, Icon }) => (
        <DropdownMenuRadioItem key={value} value={value} className="cursor-pointer">
          <Icon />
          {t(labelKey)}
        </DropdownMenuRadioItem>
      ))}
    </DropdownMenuRadioGroup>
  )
}

/**
 * 主题风格选项(radio 列表, 不含外层菜单)
 *
 * 与明暗三态正交: 只写 `<html data-theme>`, 不触碰 `.dark`。
 * 每项前的色点用局部 data-theme 作用域渲染该主题的主色, 所见即所得。
 * 切换走 useThemeStyleTransition, 动效开启时与明暗切换共用交叉淡化。
 */
export function ThemeStyleMenuItems() {
  const setThemeStyle = useThemeStyleTransition()
  const { themeId } = useThemeStyle()
  const mounted = useHydrated()
  const current = mounted ? themeId : DEFAULT_THEME_ID
  const { t } = useI18n()

  return (
    <>
      <DropdownMenuLabel className="text-xs text-muted-foreground">
        {t('nav.theme.style')}
      </DropdownMenuLabel>
      <DropdownMenuRadioGroup
        value={current}
        onValueChange={(value) => setThemeStyle(normalizeThemeId(value))}
      >
        {THEME_REGISTRY.map((meta) => (
          <DropdownMenuRadioItem key={meta.id} value={meta.id} className="cursor-pointer">
            <span data-theme={meta.id} className="size-3 rounded-full bg-primary" />
            {t(meta.labelKey)}
          </DropdownMenuRadioItem>
        ))}
      </DropdownMenuRadioGroup>
    </>
  )
}

/**
 * 主题切换器(三态)
 *
 * 触发按钮展示当前生效模式的图标; 菜单用 radio 语义标注选中项。
 * system 模式下操作系统主题变化时, next-themes 会实时切换并同步按钮图标。
 * side/align 可按放置位置调整菜单弹出方向(左侧面板用 right, 登录页右上角用 bottom)。
 * onOpenChange: 菜单开关回调(左侧面板用于锁定/释放悬停浮层)。
 */
export function ThemeToggle({
  side = 'right',
  align = 'end',
  onOpenChange,
}: {
  side?: 'top' | 'right' | 'bottom' | 'left'
  align?: 'start' | 'center' | 'end'
  /** 菜单开关回调(悬停浮层场景用于锁定/释放左侧面板) */
  onOpenChange?: (open: boolean) => void
}) {
  const current = useCurrentThemeMode()
  const TriggerIcon = THEME_OPTIONS.find((o) => o.value === current)?.Icon ?? Monitor
  const { enabled: motionEnabled } = useMotion()
  const { t } = useI18n()

  return (
    <DropdownMenu
      onOpenChange={onOpenChange}
      // 非模态: 打开菜单时不屏蔽外部指针事件, 避免鼠标下的按钮/浮层面板立刻收到 mouseleave
      modal={false}
    >
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          className="cursor-pointer text-muted-foreground focus-visible:ring-0"
          aria-label={t('nav.theme.switch')}
          title={t('nav.theme.switch')}
        >
          <TriggerIcon key={current} className={motionEnabled ? 'motion-icon-swap' : undefined} />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align={align} side={side}>
        <ThemeModeMenuItems />
        <DropdownMenuSeparator />
        <ThemeStyleMenuItems />
        <DropdownMenuSeparator />
        <MotionToggle className="cursor-default" />
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
