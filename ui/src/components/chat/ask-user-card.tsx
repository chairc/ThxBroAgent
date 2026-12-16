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

import { useCallback, useId, useMemo, useRef, useState } from 'react'
import { ArrowRight, Check, HelpCircle, Loader2, PenLine } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { useI18n } from '@/i18n/provider'

export type AskUserCardProps = Readonly<{
  /** 模型反问的问题文本 */
  question: string
  /** 模型提供的候选答案(缺失/非法值按空列表降级) */
  options?: string[]
  className?: string
  /**
   * 提交用户回答
   *
   * 缺省表示为历史提问或只读视图: 选项禁用且不展示自定义输入入口。
   */
  onAnswer?: (answer: string) => void | Promise<void>
}>

/**
 * 模型反问卡片
 *
 * 把仅靠正文展示的 ask_user 提问升级为显式问答区: 问题突出展示,
 * 模型给出的候选答案可一键发送, 并始终保留自定义回答入口。
 */
export function AskUserCard({ question, options, className, onAnswer }: AskUserCardProps) {
  const { t } = useI18n()
  const [customOpen, setCustomOpen] = useState(false)
  const [customText, setCustomText] = useState('')
  const [pending, setPending] = useState(false)
  const [answered, setAnswered] = useState(false)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const headingId = useId()

  // 前端侧二次规范化: 旧事件缺失/脏值不抛错, 空项与重复项不渲染
  const normalizedOptions = useMemo(() => {
    if (!Array.isArray(options)) return []
    const seen = new Set<string>()
    const list: string[] = []
    for (const raw of options) {
      if (typeof raw !== 'string') continue
      const text = raw.trim()
      if (!text || seen.has(text)) continue
      seen.add(text)
      list.push(text)
      if (list.length >= 6) break
    }
    return list
  }, [options])

  const interactive = Boolean(onAnswer) && !answered

  const submit = useCallback(
    async (value: string) => {
      const answer = value.trim()
      if (!answer || !interactive || pending || !onAnswer) return
      setPending(true)
      try {
        await onAnswer(answer)
        setAnswered(true)
        setCustomOpen(false)
        setCustomText('')
      } catch {
        // 发送失败由上层提示；保留交互态让用户重试
      } finally {
        setPending(false)
      }
    },
    [interactive, onAnswer, pending],
  )

  const openCustom = () => {
    setCustomOpen(true)
    requestAnimationFrame(() => textareaRef.current?.focus())
  }

  const handleCustomKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Escape') {
      event.preventDefault()
      setCustomOpen(false)
      return
    }
    if (event.key === 'Enter' && !event.shiftKey) {
      // 中文输入法组合态下的 Enter 用于确认候选词, 不触发发送
      if (event.nativeEvent.isComposing) return
      event.preventDefault()
      void submit(customText)
    }
  }

  return (
    <section
      aria-labelledby={headingId}
      className={cn('w-full rounded-xl border border-primary/25 bg-primary/[0.04] p-3', className)}
    >
      <header className="flex items-center gap-2">
        <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
          <HelpCircle size={15} />
        </span>
        <div className="min-w-0 flex-1">
          <p id={headingId} className="text-xs font-semibold text-primary">
            {t('chat.ask.title')}
          </p>
          <p className="text-[11px] text-muted-foreground">
            {answered ? t('chat.ask.answered') : t('chat.ask.hint')}
          </p>
        </div>
      </header>

      <div className="mt-2 text-sm text-foreground">
        <MarkdownContent content={question} />
      </div>

      {normalizedOptions.length > 0 && (
        <div className="mt-3">
          <p className="mb-1.5 text-xs text-muted-foreground">{t('chat.ask.optionsLabel')}</p>
          <div className="flex flex-col gap-1.5">
            {normalizedOptions.map((option, index) => (
              <button
                key={`${index}-${option}`}
                type="button"
                aria-label={option}
                disabled={!interactive || pending}
                onClick={() => void submit(option)}
                className="group flex w-full items-center gap-2 rounded-lg border border-border bg-background px-3 py-2 text-left text-sm text-foreground outline-none transition-colors hover:border-primary/40 hover:bg-primary/5 focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
              >
                <span className="flex size-5 shrink-0 items-center justify-center rounded-md bg-muted text-[11px] tabular-nums text-muted-foreground">
                  {index + 1}
                </span>
                <span className="min-w-0 flex-1 whitespace-pre-wrap break-words">{option}</span>
                {pending ? (
                  <Loader2 size={14} className="shrink-0 animate-spin text-muted-foreground" />
                ) : (
                  <ArrowRight
                    size={14}
                    className="shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5"
                  />
                )}
              </button>
            ))}
          </div>
        </div>
      )}

      {interactive && (
        <div className="mt-2">
          {customOpen ? (
            <div className="rounded-lg border border-border bg-background p-2">
              <textarea
                ref={textareaRef}
                value={customText}
                onChange={(event) => setCustomText(event.target.value)}
                onKeyDown={handleCustomKeyDown}
                rows={2}
                placeholder={t('chat.ask.customPlaceholder')}
                aria-label={t('chat.ask.custom')}
                className="w-full resize-none rounded-md bg-transparent text-sm outline-none placeholder:text-muted-foreground"
              />
              <div className="mt-1.5 flex justify-end gap-2">
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setCustomOpen(false)}
                  disabled={pending}
                >
                  {t('chat.ask.cancel')}
                </Button>
                <Button
                  size="sm"
                  onClick={() => void submit(customText)}
                  disabled={!customText.trim() || pending}
                >
                  {pending ? <Loader2 className="size-3.5 animate-spin" /> : <Check className="size-3.5" />}
                  {t('chat.ask.send')}
                </Button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              onClick={openCustom}
              className="inline-flex w-full items-center gap-1.5 rounded-lg border border-dashed border-border px-3 py-1.5 text-xs text-muted-foreground outline-none transition-colors hover:border-primary/40 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
            >
              <PenLine size={13} />
              {t('chat.ask.custom')}
            </button>
          )}
        </div>
      )}
    </section>
  )
}
