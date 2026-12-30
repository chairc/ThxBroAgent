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

import type { CSSProperties } from 'react'
import { Bot, Check, X } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { BotInboundPanel } from '@/components/bots/bot-inbound-panel'
import type { AdminBot } from '@/lib/api/bots'
import { useI18n } from '@/i18n/provider'

/** 可用 Bot：启用且存在已发布版本（与后端群聊创建校验一致） */
function isUsable(bot: AdminBot): boolean {
  return bot.status === 'active' && bot.version_status === 'published'
}

/** 群聊创建标签页内容渲染（引导、可用 Bot 选择网格与空态/加载态） */
type BotGroupTabContentProps = {
  /** Bot 目录列表 */
  bots: AdminBot[]
  /** 是否正在加载列表 */
  loading: boolean
  /** 后端是否处于未启用状态 */
  disabled: boolean
  /** 是否具备写码 */
  canWrite: boolean
  /** 当前已选中的 Bot id 列表 */
  selected: string[]
  /** 当前协调者 Bot id */
  coordinator: string | null
  /** 是否启用动效类名 */
  motionEnabled: boolean
  /** 是否展示首次使用引导 */
  guideVisible: boolean
  /** 关闭首次使用引导 */
  onDismissGuide: () => void
  /** 勾选/取消 Bot */
  onToggle: (botId: string) => void
}

/**
 * 群聊创建标签页主体
 *
 * @param props 列表状态、选择状态与交互回调
 * @returns 群聊标签页内容
 */
export function BotGroupTabContent({
  bots,
  loading,
  disabled,
  canWrite,
  selected,
  coordinator,
  motionEnabled,
  guideVisible,
  onDismissGuide,
  onToggle,
}: BotGroupTabContentProps) {
  const { t } = useI18n()
  const usableCount = bots.filter(isUsable).length

  return (
    <>
      {guideVisible && (
        <div className="mb-4 flex items-start gap-2 rounded-lg border bg-muted/30 p-3 text-sm">
          <div className="min-w-0 flex-1">
            <div className="font-medium">{t('bots.page.tour.title')}</div>
            <p className="mt-0.5 text-xs text-muted-foreground">
              {t('bots.page.tour.body')}
            </p>
          </div>
          <Button
            size="icon-xs"
            variant="ghost"
            className="shrink-0 cursor-pointer"
            title={t('bots.page.tour.dismiss')}
            onClick={onDismissGuide}
          >
            <X />
          </Button>
        </div>
      )}

      <p className="mb-4 text-sm text-muted-foreground">
        {t('bots.page.intro')}
      </p>

      {disabled && (
        <div className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
          {t('bots.page.groupDisabled')}
        </div>
      )}

      {!disabled && loading && bots.length === 0 && (
        <p className="text-sm text-muted-foreground">{t('bots.page.loading')}</p>
      )}

      {!disabled && !loading && bots.length === 0 && (
        <div className={`rounded-lg border border-dashed p-6 text-sm text-muted-foreground${motionEnabled ? ' motion-fade-up' : ''}`}>
          {t('bots.page.empty')}
        </div>
      )}

      {!disabled && bots.length > 0 && (
        <>
          <div className="mb-2 text-xs text-muted-foreground">
            {t('bots.page.availableCount', { usable: usableCount, total: bots.length })}
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {bots.map((bot, index) => {
              const usable = isUsable(bot)
              const checked = selected.includes(bot.id)
              const isCoordinator = coordinator === bot.id && checked
              return (
                <button
                  key={bot.id}
                  type="button"
                  disabled={!usable || !canWrite}
                  onClick={() => onToggle(bot.id)}
                  className={`${[
                    'flex flex-col gap-2 rounded-lg border p-3 text-left transition-colors',
                    usable
                      ? 'cursor-pointer hover:bg-accent/50'
                      : 'cursor-not-allowed opacity-60',
                    checked ? 'border-primary bg-accent/40' : 'bg-card',
                  ].join(' ')}${motionEnabled ? ' motion-list-item' : ''}`}
                  style={
                    motionEnabled
                      ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                      : undefined
                  }
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex min-w-0 items-center gap-2">
                      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-muted">
                        <Bot className="h-4 w-4" />
                      </span>
                      <div className="min-w-0">
                        <div className="truncate text-sm font-medium">{bot.name}</div>
                        <div className="truncate text-xs text-muted-foreground">
                          {bot.slug}
                        </div>
                      </div>
                    </div>
                    <span
                      className={[
                        'flex h-5 w-5 shrink-0 items-center justify-center rounded border',
                        checked
                          ? 'border-primary bg-primary text-primary-foreground'
                          : 'border-muted-foreground/30',
                      ].join(' ')}
                      aria-hidden
                    >
                      {checked && <Check className="h-3.5 w-3.5" />}
                    </span>
                  </div>
                  <p className="line-clamp-2 min-h-8 text-xs text-muted-foreground">
                    {bot.description || t('bots.page.noDescription')}
                  </p>
                  <div className="flex items-center gap-2">
                    {usable ? (
                      <Badge variant="secondary">{t('bots.page.badge.available')}</Badge>
                    ) : (
                      <Badge variant="outline">{t('bots.page.badge.unavailable')}</Badge>
                    )}
                    {isCoordinator && <Badge>{t('bots.page.badge.coordinator')}</Badge>}
                  </div>
                </button>
              )
            })}
          </div>
        </>
      )}
    </>
  )
}

/** 入站协议标签页内容渲染（未启用/加载/空态与面板） */
type BotInboundTabContentProps = {
  /** Bot 目录列表 */
  bots: AdminBot[]
  /** 是否正在加载列表 */
  loading: boolean
  /** 后端是否处于未启用状态 */
  disabled: boolean
  /** 是否具备写码 */
  canWrite: boolean
}

/**
 * 入站协议标签页主体
 *
 * @param props 列表状态与写权限
 * @returns 入站标签页内容
 */
export function BotInboundTabContent({
  bots,
  loading,
  disabled,
  canWrite,
}: BotInboundTabContentProps) {
  const { t } = useI18n()

  return (
    <>
      {disabled && (
        <div className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
          {t('bots.page.disabled')}
        </div>
      )}
      {!disabled && loading && bots.length === 0 && (
        <p className="text-sm text-muted-foreground">{t('bots.page.loading')}</p>
      )}
      {!disabled && !loading && bots.length === 0 && (
        <div className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
          {t('bots.page.empty')}
        </div>
      )}
      {!disabled && bots.length > 0 && <BotInboundPanel bots={bots} canWrite={canWrite} />}
    </>
  )
}
