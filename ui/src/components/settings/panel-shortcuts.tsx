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
 * 设置面板: 快捷键修改
 *
 * 点击键位进入录制态(按下组合键即写入绑定, Esc 取消), 右侧垃圾桶清除绑定;
 * 绑定存本机并实时同步到左侧面板的键位提示与全局监听。
 */
import { useEffect, useState } from 'react'
import { RotateCcw, Trash2 } from 'lucide-react'
import { Kbd } from '@/components/ui/kbd'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import { useShortcutBindings } from '@/hooks/use-shortcut-bindings'
import { useI18n } from '@/i18n/provider'
import {
  comboFromKeyboardEvent,
  formatCombo,
  resetShortcutBindings,
  setShortcutBinding,
} from '@/lib/ui/shortcut-bindings'
import { SHORTCUT_ENTRIES } from '@/lib/ui/shortcuts'

export function PanelShortcuts() {
  const { t } = useI18n()
  const bindings = useShortcutBindings()
  // 正在录制按键的动作标识; null 表示未录制
  const [recording, setRecording] = useState<string | null>(null)

  // 录制态接管键盘: 捕获阶段拦截, 避免触发左侧面板快捷键与浏览器默认行为
  useEffect(() => {
    if (!recording) return

    const handleKeyDown = (event: KeyboardEvent) => {
      event.preventDefault()
      event.stopPropagation()
      if (event.key === 'Escape') {
        setRecording(null)
        return
      }
      const combo = comboFromKeyboardEvent(event)
      if (!combo) return
      setShortcutBinding(recording, combo)
      setRecording(null)
    }

    window.addEventListener('keydown', handleKeyDown, true)
    return () => window.removeEventListener('keydown', handleKeyDown, true)
  }, [recording])

  return (
    <SettingsPanelShell titleKey="settings.shortcuts.title" descriptionKey="settings.shortcuts.description">
      <div className="rounded-lg border">
        <div className="flex items-center justify-between gap-4 border-b px-4 py-2 text-xs font-medium text-muted-foreground">
          <span>{t('settings.shortcuts.action')}</span>
          {/* mr-8 = 垃圾桶按钮宽(size-7) + 间距(gap-1), 让标题与键位按钮右缘对齐而非垃圾桶 */}
          <span className="mr-8">{t('settings.shortcuts.keys')}</span>
        </div>
        <ul className="flex flex-col">
          {SHORTCUT_ENTRIES.map((entry) => {
            const combo = bindings[entry.letter] ?? null
            const isRecording = recording === entry.letter

            return (
              <li
                key={entry.letter}
                className="flex items-center justify-between gap-4 border-b px-4 py-1.5 text-sm last:border-b-0"
              >
                <span className="min-w-0 truncate">{t(entry.labelKey)}</span>
                <div className="flex shrink-0 items-center gap-1">
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <button
                        type="button"
                        aria-label={isRecording ? t('settings.shortcuts.recording') : t('settings.shortcuts.record')}
                        aria-pressed={isRecording}
                        onClick={() => setRecording(isRecording ? null : entry.letter)}
                        className={`flex h-7 min-w-24 items-center justify-center rounded-md border px-2 text-xs transition-colors outline-none cursor-pointer focus-visible:ring-2 focus-visible:ring-ring/50 ${
                          isRecording
                            ? 'border-primary text-primary'
                            : 'hover:bg-muted'
                        }`}
                      >
                        {isRecording ? (
                          <span className="truncate">{t('settings.shortcuts.recording')}</span>
                        ) : combo ? (
                          <Kbd>{formatCombo(combo)}</Kbd>
                        ) : (
                          <span className="text-muted-foreground">{t('settings.shortcuts.empty')}</span>
                        )}
                      </button>
                    </TooltipTrigger>
                    <TooltipContent side="top">
                      {isRecording ? t('settings.shortcuts.recording') : t('settings.shortcuts.record')}
                    </TooltipContent>
                  </Tooltip>
                  <button
                    type="button"
                    aria-label={t('settings.shortcuts.clear')}
                    title={t('settings.shortcuts.clear')}
                    disabled={!combo}
                    onClick={() => setShortcutBinding(entry.letter, null)}
                    className="inline-flex size-7 items-center justify-center rounded-md text-muted-foreground transition-colors outline-none cursor-pointer hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-transparent"
                  >
                    <Trash2 className="size-3.5" />
                  </button>
                </div>
              </li>
            )
          })}
        </ul>
      </div>
      <button
        type="button"
        onClick={() => {
          setRecording(null)
          resetShortcutBindings()
        }}
        className="inline-flex w-fit cursor-pointer items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs text-muted-foreground transition-colors outline-none hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50"
      >
        <RotateCcw className="size-3.5" />
        {t('settings.shortcuts.reset')}
      </button>
    </SettingsPanelShell>
  )
}
