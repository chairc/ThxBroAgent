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
 * 设置面板统一外壳
 *
 * 统一右栏面板的标题、说明与内边距, 避免六个面板各自维护一套间距。
 */
import type { ReactNode } from 'react'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'

export type SettingsPanelShellProps = Readonly<{
  titleKey: MessageKey
  descriptionKey?: MessageKey
  children?: ReactNode
}>

export function SettingsPanelShell({ titleKey, descriptionKey, children }: SettingsPanelShellProps) {
  const { t } = useI18n()

  return (
    <div className="flex flex-col gap-4 p-4 sm:p-6">
      <header className="flex flex-col gap-1">
        <h2 className="text-base font-semibold">{t(titleKey)}</h2>
        {descriptionKey && <p className="text-sm text-muted-foreground">{t(descriptionKey)}</p>}
      </header>
      {children}
    </div>
  )
}
