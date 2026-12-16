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
 * 主题三态与右上角主题按钮同源(next-themes), 水合前固定按 system 解析,
 * 避免服务端与客户端渲染不一致导致图标/选中态闪烁。
 */
import { useTheme } from 'next-themes'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import { useHydrated } from '@/hooks/use-hydrated'
import { useThemeTransition } from '@/hooks/use-theme-transition'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'

/** 主题三态 */
type ThemeMode = 'system' | 'light' | 'dark'

/** 三态选项(顺序即展示顺序) */
const THEME_OPTIONS: ReadonlyArray<{ value: ThemeMode; labelKey: MessageKey }> = [
  { value: 'system', labelKey: 'nav.theme.followSystem' },
  { value: 'light', labelKey: 'nav.theme.light' },
  { value: 'dark', labelKey: 'nav.theme.dark' },
]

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
    </SettingsPanelShell>
  )
}
