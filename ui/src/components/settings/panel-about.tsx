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
 * 设置面板: 关于和获取帮助
 *
 * 展示运行期应用名与开发者(后台配置优先, 未配置不展示该行),
 * 以及官方仓库入口(与左下角「帮助与更多」子菜单指向同一地址)。
 */
import { ExternalLink, Github } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import { useI18n } from '@/i18n/provider'
import { useAppSettings } from '@/providers/app-settings-provider'

/** 官方仓库地址 */
const REPOSITORY_URL = 'https://github.com/chairc/ThxBro'

export function PanelAbout() {
  const { t } = useI18n()
  const { app_name: appName, app_creator: appCreator } = useAppSettings()

  return (
    <SettingsPanelShell titleKey="settings.about.title">
      <div className="flex flex-col gap-4">
        <div className="rounded-lg border px-4 py-1">
          <div className="flex items-center justify-between gap-4 border-b py-2 text-sm">
            <span className="text-muted-foreground">{t('settings.about.name')}</span>
            <span className="min-w-0 break-words text-right">{appName}</span>
          </div>
          {appCreator && (
            <div className="flex items-center justify-between gap-4 py-2 text-sm">
              <span className="text-muted-foreground">{t('settings.about.creator')}</span>
              <span className="min-w-0 break-words text-right">{appCreator}</span>
            </div>
          )}
        </div>
        <div className="flex flex-col gap-2 rounded-lg border p-4">
          <p className="text-sm font-medium">{t('settings.about.repository')}</p>
          <p className="text-xs text-muted-foreground">{t('settings.about.repositoryHint')}</p>
          <Button asChild variant="outline" size="sm" className="w-fit">
            <a href={REPOSITORY_URL} target="_blank" rel="noopener noreferrer">
              <Github />
              {t('settings.about.repository')}
              <ExternalLink className="size-3.5" />
            </a>
          </Button>
        </div>
      </div>
    </SettingsPanelShell>
  )
}
