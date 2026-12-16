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
 * 设置面板: 对话流
 *
 * 三项本机偏好(右侧操作面板自动展开 / 运行中发送方式 / 工具明细展示),
 * 切换即写入本机存储并向所有已挂载的会话视图广播, 无需刷新页面。
 * 默认值与改动前行为一致: 自动展开开启、排队发送、简洁展示。
 */
import { Switch } from '@/components/ui/switch'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import { useChatFlowPrefs } from '@/hooks/use-chat-flow-prefs'
import { useI18n } from '@/i18n/provider'
import type { ChatProcessDisplay, ChatSendMode } from '@/lib/ui/chat-flow-prefs'

export function PanelChatFlow() {
  const { t } = useI18n()
  const [prefs, update] = useChatFlowPrefs()

  const sendModeHint =
    prefs.sendMode === 'immediate'
      ? t('settings.chatFlow.sendMode.immediateHint')
      : t('settings.chatFlow.sendMode.queueHint')
  const processDisplayHint =
    prefs.processDisplay === 'detailed'
      ? t('settings.chatFlow.processDisplay.detailedHint')
      : t('settings.chatFlow.processDisplay.compactHint')

  return (
    <SettingsPanelShell
      titleKey="settings.chatFlow.title"
      descriptionKey="settings.chatFlow.description"
    >
      <div className="flex flex-col gap-3">
        <div className="flex items-start justify-between gap-3 rounded-lg border px-4 py-3">
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="text-sm">{t('settings.chatFlow.autoOpenPanel')}</span>
            <span className="text-xs text-muted-foreground">
              {t('settings.chatFlow.autoOpenPanelHint')}
            </span>
          </div>
          <Switch
            checked={prefs.autoOpenMachinePanel}
            onCheckedChange={(checked) => update({ autoOpenMachinePanel: checked })}
            aria-label={t('settings.chatFlow.autoOpenPanel')}
          />
        </div>

        <div className="flex flex-col gap-2 rounded-lg border px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-sm">{t('settings.chatFlow.sendMode')}</span>
            <SegmentedControl<ChatSendMode>
              ariaLabel={t('settings.chatFlow.sendMode')}
              value={prefs.sendMode}
              onChange={(value) => update({ sendMode: value })}
              options={[
                { value: 'queue', label: t('settings.chatFlow.sendMode.queue') },
                { value: 'immediate', label: t('settings.chatFlow.sendMode.immediate') },
              ]}
            />
          </div>
          <p className="text-xs text-muted-foreground">{sendModeHint}</p>
        </div>

        <div className="flex flex-col gap-2 rounded-lg border px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-sm">{t('settings.chatFlow.processDisplay')}</span>
            <SegmentedControl<ChatProcessDisplay>
              ariaLabel={t('settings.chatFlow.processDisplay')}
              value={prefs.processDisplay}
              onChange={(value) => update({ processDisplay: value })}
              options={[
                { value: 'compact', label: t('settings.chatFlow.processDisplay.compact') },
                { value: 'detailed', label: t('settings.chatFlow.processDisplay.detailed') },
              ]}
            />
          </div>
          <p className="text-xs text-muted-foreground">{processDisplayHint}</p>
        </div>
      </div>
    </SettingsPanelShell>
  )
}
