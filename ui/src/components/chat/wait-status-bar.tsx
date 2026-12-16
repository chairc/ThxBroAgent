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

import { Loader2 } from 'lucide-react'
import { formatDuration } from '@/lib/session/session-events'
import { useI18n } from '@/i18n/provider'
import type { WaitStatus } from '@/lib/session/wait-status'

export type WaitStatusBarProps = Readonly<{
  status: WaitStatus
  /** 无起点信息时的兜底文案（与旧思考指示器一致） */
  fallbackText?: string
  /** 停止本轮（只读/无权限时不传，按钮隐藏） */
  onStop?: () => void
}>

/**
 * U2 等待状态条：阶段 · 正在做什么 · 已等待 x
 *
 * 数据全部来自既有事件流（父级每秒注入 nowMs，本组件不发起任何请求）。
 * 最近事件静默超过阈值时追加一行"可以继续等或先停在这里"，并提供停止入口。
 */
export function WaitStatusBar({ status, fallbackText, onStop }: WaitStatusBarProps) {
  const { t } = useI18n()
  const primary =
    status.startedAtMs === null
      ? (fallbackText ?? t('chat.wait.fallback'))
      : t('chat.wait.primary', {
          phase: status.phaseLabel,
          action: status.action,
          duration: formatDuration(status.elapsedSec),
        })

  return (
    <div className="flex flex-col gap-1 py-3 text-sm text-muted-foreground" data-testid="wait-status-bar" role="status">
      <div className="flex items-center gap-2">
        <Loader2 className="size-4 animate-spin" />
        <span data-testid="wait-status-primary">{primary}</span>
      </div>
      {status.waitingOn && (
        <div className="pl-6 text-xs" data-testid="wait-status-waiting-on">
          {status.waitingOn}
        </div>
      )}
      {status.stalled && (
        <div className="flex items-center gap-2 pl-6 text-xs" data-testid="wait-status-stalled">
          <span>{t('chat.wait.stalled')}</span>
          {onStop && (
            <button
              type="button"
              onClick={onStop}
              className="cursor-pointer rounded border px-2 py-0.5 text-xs hover:bg-muted"
              aria-label={t('chat.wait.stopAria')}
            >
              {t('chat.wait.stop')}
            </button>
          )}
        </div>
      )}
    </div>
  )
}
