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
 * 设置面板: 功能(常规偏好)
 *
 * 汇总界面动效与显示语言两个客户端偏好; i18n 关闭时不渲染语言行,
 * 与改动前「无语言入口」的表现一致。
 */
import { SegmentedControl } from '@/components/ui/segmented-control'
import { MotionToggle } from '@/components/toggles/motion-toggle'
import { LOCALE_LABELS, SUPPORTED_LOCALES, normalizeLocale } from '@/i18n/config'
import { useI18n } from '@/i18n/provider'
import { SettingsPanelShell } from '@/components/settings/panel-shell'

export function PanelGeneral() {
  const { t, locale, setLocale, enabled } = useI18n()

  return (
    <SettingsPanelShell titleKey="settings.general.title" descriptionKey="settings.general.description">
      <div className="flex flex-col gap-3">
        <div className="rounded-lg border">
          <MotionToggle className="px-4 py-3 cursor-default" />
        </div>
        {enabled && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border px-4 py-3">
            <span className="text-sm">{t('settings.general.language')}</span>
            <SegmentedControl
              ariaLabel={t('common.switchLanguage')}
              value={locale}
              onChange={(value) => {
                const next = normalizeLocale(value)
                if (next) setLocale(next)
              }}
              options={SUPPORTED_LOCALES.map((code) => ({
                value: code,
                label: LOCALE_LABELS[code],
              }))}
            />
          </div>
        )}
      </div>
    </SettingsPanelShell>
  )
}
