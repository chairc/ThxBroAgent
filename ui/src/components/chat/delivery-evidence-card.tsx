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

import { ClipboardCheck } from 'lucide-react'

import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type { DeliveryEvidence, DeliveryEvidenceItem, DeliveryItemKind } from '@/lib/session/delivery-evidence'
import { DELIVERY_ITEMS_LIMIT, summarizeDeliveryEvidence } from '@/lib/session/delivery-evidence'

export type DeliveryEvidenceCardProps = Readonly<{
  evidence: DeliveryEvidence
  /** P1-1 证据指针: 开启时每类计数可展开到具体条目 */
  pointer?: boolean
  /** 点击证据条目: 由会话页负责回到时间线/打开预览 */
  onJumpItem?: (kind: DeliveryItemKind, id: string) => void
}>

const KIND_LABEL_KEY: Record<DeliveryItemKind, MessageKey> = {
  step: 'chat.evidence.kind.step',
  tool: 'chat.evidence.kind.tool',
  file: 'chat.evidence.kind.file',
  blocker: 'chat.evidence.kind.blocker',
}

const KIND_ORDER: DeliveryItemKind[] = ['step', 'tool', 'file', 'blocker']

/**
 * 交付凭据卡（助理层P0）
 *
 * 对标 TRAE 宝的"过程可审"：任务结束后给出可核对事实（步骤完成度、产物、
 * 工具失败、未收口项），默认折叠，不抢占最终回答的注意力。
 * 只读展示，不提供任何"重试/继续"动作——那些仍由既有失败卡与完成核对承担。
 * P1-1 起在开关开启时把每类计数展开为可点击的证据条目（关闭态只渲染计数）。
 */
export function DeliveryEvidenceCard({ evidence, pointer = false, onJumpItem }: DeliveryEvidenceCardProps) {
  const { t } = useI18n()
  const { steps, tools, files, blockers } = evidence

  const groupTotal = (kind: DeliveryItemKind) => {
    if (kind === 'step') return steps.total
    if (kind === 'tool') return tools.total
    if (kind === 'file') return files.total
    return blockers
  }
  const groups = KIND_ORDER
    .map((kind) => ({ kind, items: evidence.items.filter((item) => item.kind === kind) }))
    .filter((group) => group.items.length > 0)
  const truncated = KIND_ORDER.some((kind) => groupTotal(kind) > DELIVERY_ITEMS_LIMIT)

  return (
    <details
      className="rounded-lg border bg-card px-3 py-2 text-sm"
      data-testid="delivery-evidence"
    >
      <summary className="flex cursor-pointer list-none items-center gap-2">
        <ClipboardCheck className="size-4 shrink-0 text-muted-foreground" />
        <span className="font-medium">
          {t('chat.evidence.summary', { summary: summarizeDeliveryEvidence(evidence) })}
        </span>
        <span className="text-xs text-muted-foreground">{t('chat.evidence.hint')}</span>
      </summary>
      <ul className="mt-2 space-y-1 text-xs text-muted-foreground">
        {steps.total > 0 && (
          <li data-testid="delivery-steps">
            {t('chat.evidence.steps', { completed: steps.completed, total: steps.total })}
          </li>
        )}
        {files.total > 0 && (
          <li data-testid="delivery-files">
            {files.pending > 0
              ? t('chat.evidence.filesPending', {
                  total: files.total,
                  synced: files.synced,
                  pending: files.pending,
                })
              : t('chat.evidence.files', { total: files.total, synced: files.synced })}
          </li>
        )}
        {tools.total > 0 && (
          <li data-testid="delivery-tools">
            {tools.failed > 0
              ? t('chat.evidence.toolsFailed', { total: tools.total, failed: tools.failed })
              : t('chat.evidence.tools', { total: tools.total })}
          </li>
        )}
        {blockers > 0 && (
          <li data-testid="delivery-blockers">
            {t('chat.evidence.blockers', { count: blockers })}
          </li>
        )}
      </ul>
      {pointer && groups.length > 0 && (
        <div className="mt-2 space-y-2 border-t pt-2" data-testid="delivery-items">
          {groups.map((group) => (
            <div key={group.kind}>
              <p className="text-[11px] font-medium text-muted-foreground">
                {t('chat.evidence.groupCount', {
                  label: t(KIND_LABEL_KEY[group.kind]),
                  count: group.items.length,
                  total: groupTotal(group.kind),
                })}
              </p>
              <ul className="mt-1 space-y-0.5">
                {group.items.map((item: DeliveryEvidenceItem) => (
                  <li key={`${item.kind}:${item.id}`}>
                    <button
                      type="button"
                      className="w-full cursor-pointer truncate text-left text-xs text-muted-foreground hover:text-foreground hover:underline"
                      title={item.label}
                      data-testid={`delivery-item-${item.kind}`}
                      onClick={() => onJumpItem?.(item.kind, item.id)}
                    >
                      {item.attention && <span className="mr-1 text-amber-500">·</span>}
                      {item.label}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          {truncated && (
            <p className="text-[11px] text-muted-foreground">
              {t('chat.evidence.truncated', { limit: DELIVERY_ITEMS_LIMIT })}
            </p>
          )}
        </div>
      )}
    </details>
  )
}
