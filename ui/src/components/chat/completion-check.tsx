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

import { CircleAlert } from 'lucide-react'
import type { CompletionCheckBlocker } from '@/lib/session/completion-check'
import { useI18n } from '@/i18n/provider'

export type CompletionCheckBarProps = Readonly<{
  blockers: CompletionCheckBlocker[]
  /** 跳转到对应面板（只读模式不传 → 不渲染"查看"） */
  onJump?: (jump: string) => void
}>

/**
 * U3 完成核对条（warn）
 *
 * 只提示不阻断：任务仍显示为已完成，本组件只在最终回答下方提示"还有哪些项没收回"，
 * 默认折叠，展开后逐条列出；有跳转目标时给"查看"入口。
 */
export function CompletionCheckBar({ blockers, onJump }: CompletionCheckBarProps) {
  const { t } = useI18n()
  if (blockers.length === 0) return null
  return (
    <details
      className="rounded-lg border border-amber-300/70 bg-amber-50/60 px-3 py-2 text-sm dark:border-amber-500/40 dark:bg-amber-500/10"
      data-testid="completion-check"
    >
      <summary className="flex cursor-pointer list-none items-center gap-2 text-amber-900 dark:text-amber-200">
        <CircleAlert className="size-4 shrink-0" />
        <span className="font-medium" data-testid="completion-check-title">
          {t('chat.completionCheck.title', { count: blockers.length })}
        </span>
        <span className="text-xs font-normal text-amber-700 dark:text-amber-300/80">{t('chat.completionCheck.hintOnly')}</span>
      </summary>
      <ul className="mt-2 space-y-1">
        {blockers.map((blocker, index) => (
          <li
            key={`${blocker.kind}-${index}`}
            className="flex items-start justify-between gap-2 text-amber-900 dark:text-amber-100"
            data-testid="completion-check-item"
          >
            <span className="flex-1 leading-5">{blocker.text}</span>
            {blocker.jump && onJump && (
              <button
                type="button"
                onClick={() => onJump(blocker.jump as string)}
                className="shrink-0 cursor-pointer rounded border border-amber-400/70 px-2 py-0.5 text-xs hover:bg-amber-100 dark:hover:bg-amber-500/20"
                aria-label={t('chat.completionCheck.viewAria', { text: blocker.text })}
              >
                {t('chat.completionCheck.view')}
              </button>
            )}
          </li>
        ))}
      </ul>
    </details>
  )
}
