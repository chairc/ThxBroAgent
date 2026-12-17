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
 * 设置面板: 外观
 *
 * 明暗三态与右上角主题按钮同源(next-themes), 主题风格走独立的 data-theme 轴,
 * 两者互不影响; 水合前都固定按默认值解析,
 * 避免服务端与客户端渲染不一致导致图标/选中态闪烁。
 */
import React from 'react'
import { useTheme } from 'next-themes'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import { useHydrated } from '@/hooks/use-hydrated'
import { useThemeTransition } from '@/hooks/use-theme-transition'
import { useThemeStyleTransition } from '@/hooks/use-theme-style'
import { useThemeStyle } from '@/providers/theme-style-provider'
import { DEFAULT_THEME_ID, THEME_REGISTRY, type ThemeId } from '@/lib/ui/theme-registry'
import { useI18n } from '@/i18n/provider'
import { cn } from '@/lib/utils'
import type { MessageKey } from '@/i18n/types'

/** 主题三态 */
type ThemeMode = 'system' | 'light' | 'dark'

/** 三态选项(顺序即展示顺序) */
const THEME_OPTIONS: ReadonlyArray<{ value: ThemeMode; labelKey: MessageKey }> = [
  { value: 'system', labelKey: 'nav.theme.followSystem' },
  { value: 'light', labelKey: 'nav.theme.light' },
  { value: 'dark', labelKey: 'nav.theme.dark' },
]

/**
 * 主题风格色卡(radio 组)
 *
 * 每个色卡用局部 data-theme 作用域渲染该主题的主色 / 强调色 / 弱化色,
 * 因此色块随明暗模式实时变化, 所见即所得; 方向键在组内循环切换并选中。
 */
function ThemeStylePicker() {
  const { t } = useI18n()
  const { themeId } = useThemeStyle()
  const setThemeStyle = useThemeStyleTransition()
  const mounted = useHydrated()
  const current = mounted ? themeId : DEFAULT_THEME_ID
  const buttons = React.useRef<Partial<Record<ThemeId, HTMLButtonElement | null>>>({})

  const select = (id: ThemeId) => {
    setThemeStyle(id)
    buttons.current[id]?.focus()
  }

  const handleKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    const index = THEME_REGISTRY.findIndex((meta) => meta.id === current)
    if (index < 0) return
    const total = THEME_REGISTRY.length
    let nextIndex: number | null = null
    if (event.key === 'ArrowRight' || event.key === 'ArrowDown') nextIndex = (index + 1) % total
    if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') nextIndex = (index - 1 + total) % total
    if (nextIndex === null) return
    event.preventDefault()
    select(THEME_REGISTRY[nextIndex].id)
  }

  return (
    <div
      role="radiogroup"
      aria-label={t('settings.appearance.themeStyle')}
      onKeyDown={handleKeyDown}
      className="grid grid-cols-2 gap-2 sm:grid-cols-4"
    >
      {THEME_REGISTRY.map((meta) => {
        const checked = current === meta.id
        return (
          <button
            key={meta.id}
            ref={(node) => {
              buttons.current[meta.id] = node
            }}
            type="button"
            role="radio"
            aria-checked={checked}
            aria-label={t(meta.labelKey)}
            tabIndex={checked ? 0 : -1}
            data-theme={meta.id}
            onClick={() => setThemeStyle(meta.id)}
            className={cn(
              'flex min-h-9 cursor-pointer items-center gap-2 rounded-md border bg-background px-2 py-1.5 text-left text-sm text-foreground',
              checked ? 'border-ring ring-ring/50 ring-[3px]' : 'border-border hover:bg-accent',
            )}
          >
            <span className="flex shrink-0 items-center gap-1">
              <span className="size-3 rounded-full border border-border bg-primary" />
              <span className="size-3 rounded-full border border-border bg-accent" />
              <span className="size-3 rounded-full border border-border bg-muted" />
            </span>
            <span className="truncate">{t(meta.labelKey)}</span>
          </button>
        )
      })}
    </div>
  )
}

export function PanelAppearance() {
  const { t } = useI18n()
  const { theme } = useTheme()
  const setTheme = useThemeTransition()
  const mounted = useHydrated()
  const current = mounted ? ((theme as ThemeMode) ?? 'system') : 'system'

  return (
    <SettingsPanelShell titleKey="settings.appearance.title" descriptionKey="settings.appearance.description">
      <div className="flex flex-col gap-2 rounded-lg border px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-sm">{t('settings.appearance.theme')}</span>
          <SegmentedControl
            ariaLabel={t('settings.appearance.theme')}
            value={current}
            onChange={setTheme}
            options={THEME_OPTIONS.map((option) => ({
              value: option.value,
              label: t(option.labelKey),
            }))}
          />
        </div>
        <p className="text-xs text-muted-foreground">{t('settings.appearance.themeHint')}</p>
      </div>
      <div className="flex flex-col gap-2 rounded-lg border px-4 py-3">
        <span className="text-sm">{t('settings.appearance.themeStyle')}</span>
        <ThemeStylePicker />
        <p className="text-xs text-muted-foreground">{t('settings.appearance.themeStyleHint')}</p>
      </div>
    </SettingsPanelShell>
  )
}
