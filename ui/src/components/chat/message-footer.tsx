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
 * 消息底部操作条
 *
 * 展示事件时间、可选模型徽标与复制按钮, 复制成功 1500ms 后复位提示状态。
 */
import { useCallback, useRef, useState } from 'react'
import { CheckIcon, Copy } from 'lucide-react'
import { toast } from 'sonner'
import { cn } from '@/lib/utils'
import { copyTextToClipboard } from '@/lib/ui/clipboard'
import { useI18n } from '@/i18n/provider'
import { eventTsToMs } from '@/lib/session/session-events'

/** 时间戳(毫秒) → 本地时钟 HH:mm */
function formatClockTime(ms: number): string {
  const d = new Date(ms)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

/**
 * 消息底部操作条: 时间 + 复制
 *
 * 可见性由调用方决定(提问侧悬停才显示, 回答侧常显), 因此这里始终占位
 * (h-6), 仅切换透明度, 避免 hover 时布局跳动。
 */
export function MessageFooter({
  text,
  timestamp,
  badge,
  className,
}: {
  /** 复制目标文本 */
  text: string
  /** 事件时间戳(秒级或毫秒级 Unix 时间戳, 缺失/null 则不显示时间) */
  timestamp: unknown
  /** 模型徽标(U11: 本轮实际使用的模型名; 缺失不渲染) */
  badge?: string
  className?: string
}) {
  const [copied, setCopied] = useState(false)
  const { t } = useI18n()
  // 连续点击时后一次需取消前一次的复位定时器
  const resetTimerRef = useRef<number | null>(null)

  const ts = eventTsToMs(timestamp)
  const timeLabel = ts === null ? undefined : formatClockTime(ts)

  const handleCopy = useCallback(async () => {
    const ok = await copyTextToClipboard(text)
    if (!ok) {
      toast.error(t('chat.message.copyFailed'))
      return
    }
    setCopied(true)
    if (resetTimerRef.current !== null) window.clearTimeout(resetTimerRef.current)
    resetTimerRef.current = window.setTimeout(() => setCopied(false), 1500)
  }, [text, t])

  return (
    <div className={cn('flex h-6 items-center gap-1 text-xs text-muted-foreground', className)}>
      {badge && (
        <span className="max-w-40 truncate rounded bg-muted px-1.5 py-0.5 text-xs">
          {badge}
        </span>
      )}
      {timeLabel && <span className="tabular-nums">{timeLabel}</span>}
      <button
        type="button"
        onClick={handleCopy}
        aria-label={copied ? t('chat.message.copied') : t('chat.message.copyContent')}
        title={copied ? t('chat.message.copied') : t('chat.message.copy')}
        className="inline-flex size-6 shrink-0 cursor-pointer items-center justify-center rounded-md outline-none transition-colors hover:bg-accent hover:text-foreground"
      >
        {copied ? <CheckIcon size={13} /> : <Copy size={13} />}
      </button>
    </div>
  )
}
