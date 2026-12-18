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
 * 聊天输入区模型选择器(U11)
 *
 * 胶囊按钮 + 分组面板(官方/我的模型): 按模型积分消耗倍率标注「免费」(0)
 * 或「倍率x{值}」(非 0)，官方模型展示当日配额；不可用(巡检失败/配额耗尽)置灰不可选;
 * 未选择时回落到后端默认模型。无任何可用模型时按钮变为「未配置模型」,
 * 直接跳转设置-自定义模型。选择结果由上层按会话写入 localStorage, 发送时携带 `model_id`。
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import type { CSSProperties } from 'react'
import { Check, ChevronDown, Cpu, Loader2, TriangleAlert } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { useModelFavorites } from '@/hooks/use-model-favorites'
import { modelApi } from '@/lib/api'
import type { ChatModelCatalog, ChatModelOption } from '@/lib/api/types'
import { MODEL_CATALOG_CHANGED_EVENT } from '@/lib/chat/model-selection'
import { deferTask } from '@/lib/ui/defer'
import { cn } from '@/lib/utils'

export type ModelPickerProps = Readonly<{
  /** 当前选中的模型ID; null 表示按后端默认 */
  value: string | null
  onChange: (modelId: string | null) => void
  /** 无可用模型时跳转设置-自定义模型 */
  onConfigure: () => void
}>

/** 官方模型当日配额是否已用尽 */
function isQuotaExhausted(option: ChatModelOption): boolean {
  const quota = option.quota
  if (!quota) return false
  const requestExhausted =
    quota.daily_request_limit > 0 && quota.used_requests >= quota.daily_request_limit
  const tokenExhausted =
    quota.daily_token_limit > 0 && quota.used_tokens >= quota.daily_token_limit
  return requestExhausted || tokenExhausted
}

/** 模型是否可选: 巡检明确的 unhealthy 与配额耗尽不可选(unknown 放行, 交给后端探活兜底) */
function isSelectable(option: ChatModelOption): boolean {
  return option.health_status !== 'unhealthy' && !isQuotaExhausted(option)
}

/** 解析模型积分倍率: 0 为免费；缺字段按 1 降级 */
function resolveCreditMultiplier(option: ChatModelOption): number {
  const raw = option.credit_multiplier
  return typeof raw === 'number' && Number.isFinite(raw) && raw >= 0 ? raw : 1
}

/** 倍率展示值: 整数原样，小数最多保留 4 位且去掉尾随 0 */
function formatMultiplier(value: number): string {
  return Number.isInteger(value) ? String(value) : String(Number(value.toFixed(4)))
}

export function ModelPicker({ value, onChange, onConfigure }: ModelPickerProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const { favoriteSet } = useModelFavorites()
  const [catalog, setCatalog] = useState<ChatModelCatalog | null>(null)
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading')
  const [open, setOpen] = useState(false)

  const load = useCallback(async (silent = false) => {
    if (!silent) setState('loading')
    try {
      const data = await modelApi.listChatModels()
      setCatalog(data)
      setState('ready')
    } catch {
      // 静默刷新失败时保留现有列表, 避免把可用模型误显示为加载失败
      if (!silent) setState('error')
    }
  }, [])

  useEffect(() => {
    deferTask(load)
  }, [load])

  // 模型目录变更(设置页增删改/启停)或页面重新获得焦点时静默刷新, 无需手动刷新页面
  useEffect(() => {
    const refresh = () => void load(true)
    const onVisibility = () => {
      if (document.visibilityState === 'visible') refresh()
    }
    window.addEventListener(MODEL_CATALOG_CHANGED_EVENT, refresh)
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      window.removeEventListener(MODEL_CATALOG_CHANGED_EVENT, refresh)
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [load])

  const options = useMemo(
    () => [...(catalog?.official ?? []), ...(catalog?.personal ?? [])],
    [catalog],
  )
  // 收藏分组置顶; 已收藏模型不再在官方/个人分组重复出现
  const favoriteOptions = useMemo(
    () => options.filter((option) => favoriteSet.has(option.id)),
    [options, favoriteSet],
  )
  const officialOptions = useMemo(
    () => (catalog?.official ?? []).filter((option) => !favoriteSet.has(option.id)),
    [catalog, favoriteSet],
  )
  const personalOptions = useMemo(
    () => (catalog?.personal ?? []).filter((option) => !favoriteSet.has(option.id)),
    [catalog, favoriteSet],
  )
  const defaultOption = useMemo(
    () => options.find((option) => option.id === catalog?.default_model_id) ?? null,
    [options, catalog],
  )
  const selectedOption = useMemo(
    () => (value ? options.find((option) => option.id === value) ?? null : null),
    [options, value],
  )
  const effectiveOption = selectedOption ?? defaultOption
  const noModel = state === 'ready' && options.length === 0

  // 记住的模型已被删除/停用: 清空本地选择, 回落后端默认, 避免发送时才报错
  useEffect(() => {
    if (state !== 'ready' || !value) return
    if (options.some((option) => option.id === value)) return
    onChange(null)
  }, [state, value, options, onChange])

  const handleTrigger = () => {
    if (noModel) {
      onConfigure()
      return
    }
    // 打开前静默刷新, 确保列表反映设置页最新增删改/启停(失败态交给重试按钮)
    if (!open && state === 'ready') void load(true)
    setOpen((prev) => !prev)
  }

  const handleSelect = (option: ChatModelOption) => {
    if (!isSelectable(option)) return
    onChange(option.id)
    setOpen(false)
  }

  const label =
    state === 'loading'
      ? t('chat.modelPicker.loading')
      : state === 'error'
        ? t('chat.modelPicker.loadFailedShort')
        : effectiveOption?.display_name || (noModel ? t('chat.modelPicker.notConfigured') : t('chat.modelPicker.default'))

  const renderOption = (option: ChatModelOption, index: number) => {
    const selected = effectiveOption?.id === option.id
    const selectable = isSelectable(option)
    const exhausted = isQuotaExhausted(option)
    const multiplier = resolveCreditMultiplier(option)
    return (
      <li
        key={option.id}
        className={motionEnabled ? 'motion-list-item' : undefined}
        style={motionEnabled ? ({ '--motion-index': index } as CSSProperties) : undefined}
      >
        <button
          type="button"
          role="option"
          aria-selected={selected}
          disabled={!selectable}
          onClick={() => handleSelect(option)}
          className={cn(
            'flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm transition-colors outline-none motion-press',
            selectable
              ? 'cursor-pointer hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring/50'
              : 'cursor-not-allowed opacity-50',
            selected && 'bg-accent/60',
          )}
        >
          <span className="flex size-4 shrink-0 items-center justify-center">
            {selected && <Check className="size-3.5 text-primary" aria-hidden />}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate">{option.display_name}</span>
            <span className="block truncate font-mono text-xs text-muted-foreground">
              {option.model_name}
            </span>
          </span>
          {multiplier === 0 ? (
            <Badge variant="secondary" className="shrink-0">
              {t('chat.modelPicker.free')}
            </Badge>
          ) : (
            <Badge variant="outline" className="shrink-0 tabular-nums">
              {t('chat.modelPicker.multiplier', { value: formatMultiplier(multiplier) })}
            </Badge>
          )}
          {option.is_default && (
            <Badge variant="outline" className="shrink-0">
              {t('chat.modelPicker.defaultBadge')}
            </Badge>
          )}
          {exhausted ? (
            <span className="shrink-0 text-xs text-destructive">
              {t('chat.modelPicker.quotaExhausted')}
            </span>
          ) : (
            !selectable && (
              <span className="shrink-0 text-xs text-muted-foreground">
                {t('chat.modelPicker.unavailable')}
              </span>
            )
          )}
        </button>
      </li>
    )
  }

  return (
    <div className="relative">
      {open && (
        <>
          <div
            className="fixed inset-0 z-40"
            aria-hidden
            onClick={() => setOpen(false)}
          />
          <div
            role="listbox"
            aria-label={t('chat.modelPicker.aria')}
            className={cn(
              'absolute bottom-full right-0 z-50 mb-2 max-h-72 w-72 overflow-y-auto rounded-xl border bg-popover p-2 shadow-lg',
              motionEnabled && 'motion-pop-in origin-bottom-right'
            )}
            onKeyDown={(event) => {
              if (event.key === 'Escape') setOpen(false)
            }}
          >
            {state === 'loading' ? (
              <div className="flex items-center gap-2 p-2 text-xs text-muted-foreground">
                <Loader2 className="size-3.5 animate-spin" aria-hidden />
                {t('chat.modelPicker.loading')}
              </div>
            ) : state === 'error' ? (
              <div className="flex flex-col items-start gap-2 p-2">
                <p className="text-xs text-muted-foreground">{t('chat.modelPicker.loadFailed')}</p>
                <button
                  type="button"
                  onClick={() => void load()}
                  className="cursor-pointer text-xs font-medium text-primary hover:underline"
                >
                  {t('chat.modelPicker.retry')}
                </button>
              </div>
            ) : (
              <>
                {favoriteOptions.length > 0 && (
                  <div className="mb-1">
                    <p className="px-2 py-1 text-xs font-medium text-muted-foreground">
                      {t('chat.modelPicker.favoritesGroup')}
                    </p>
                    <ul>{favoriteOptions.map((option, index) => renderOption(option, index))}</ul>
                  </div>
                )}
                {officialOptions.length > 0 && (
                  <div className="mb-1">
                    <p className="px-2 py-1 text-xs font-medium text-muted-foreground">
                      {t('chat.modelPicker.officialGroup')}
                    </p>
                    <ul>{officialOptions.map((option, index) => renderOption(option, index))}</ul>
                  </div>
                )}
                {personalOptions.length > 0 && (
                  <div>
                    <p className="px-2 py-1 text-xs font-medium text-muted-foreground">
                      {t('chat.modelPicker.personalGroup')}
                    </p>
                    <ul>{personalOptions.map((option, index) => renderOption(option, index))}</ul>
                  </div>
                )}
                {options.length === 0 && (
                  <p className="p-2 text-xs text-muted-foreground">
                    {t('chat.modelPicker.empty')}
                  </p>
                )}
              </>
            )}
          </div>
        </>
      )}

      <button
        type="button"
        aria-label={t('chat.modelPicker.aria')}
        aria-expanded={open}
        onClick={handleTrigger}
        className={cn(
          'inline-flex h-7 max-w-36 cursor-pointer items-center gap-1.5 rounded-full border px-2.5 text-xs transition-colors outline-none sm:max-w-56',
          'motion-press',
          'hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring/50',
          noModel
            ? 'border-warning-500/40 bg-warning-500/5 text-warning-600 dark:text-warning-400'
            : 'text-muted-foreground',
        )}
      >
        {noModel ? (
          <TriangleAlert className="size-3.5 shrink-0" aria-hidden />
        ) : (
          <Cpu className="size-3.5 shrink-0" aria-hidden />
        )}
        <span className="truncate">{label}</span>
        {!noModel && (
          <ChevronDown
            className={cn(
              'size-3.5 shrink-0',
              motionEnabled && 'transition-transform duration-200',
              open && 'rotate-180'
            )}
            aria-hidden
          />
        )}
      </button>
    </div>
  )
}
