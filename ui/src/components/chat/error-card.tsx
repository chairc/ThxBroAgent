'use client'

import { useMemo, useState } from 'react'
import { useRouter } from 'next/navigation'
import { CheckIcon, ChevronDown, CircleAlert, Copy } from 'lucide-react'
import { cn } from '@/lib/utils'
import { MarkdownContent } from '@/components/markdown-content'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { copyTextToClipboard } from '@/lib/clipboard'
import { useAuth } from '@/providers/auth-provider'
import { toast } from 'sonner'
import type { ErrorAction, ErrorActionName } from '@/lib/session-events'

/** 时间戳(毫秒) → 本地时钟 HH:mm */
function formatClockTime(ms: number): string {
  const d = new Date(ms)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

/** 动作默认文案（后端可下发 label 覆盖；非管理员场景在前端改写） */
const ACTION_LABELS: Record<ErrorActionName, string> = {
  retry_turn: '重试本轮',
  resume_from_here: '从这里继续',
  adjust_budget: '调整预算',
  change_approach: '换个方式',
  copy_diagnostics: '复制诊断',
  open_bot_list: '返回可用 Bot 列表',
  new_session: '新建会话',
}

/** P1-3 结构化"换路子"分支 */
export type ApproachPreset = 'readonly' | 'narrow' | 'retool'

const APPROACH_PRESETS: { key: ApproachPreset; label: string; hint: string; suffix: string; approvalMode?: string }[] = [
  {
    key: 'readonly',
    label: '只读模式重试',
    hint: '以只读权限重试：只读取与核对，不改文件、不执行变更命令。',
    suffix: '\n\n（请用只读方式重试：只读取与核对现有内容，不做任何写入或破坏性命令）',
    approvalMode: 'readonly',
  },
  {
    key: 'narrow',
    label: '缩小范围重试',
    hint: '先做最小可验证的一步，跑通后再扩展，避免一次铺得太大。',
    suffix: '\n\n（请缩小范围重试：只做最小可验证的一步，先给出最小结果，再按需扩展）',
  },
  {
    key: 'retool',
    label: '换个工具链重试',
    hint: '避开上一轮失败的工具或路径，换一种更简单、可验证的实现方式。',
    suffix: '\n\n（请换个工具链重试：不要沿用上一轮失败的工具或路径，改用更简单、可验证的方式）',
  },
]

/** 自由改写对话框里"重新发起"按钮的预填上限 */
const APPROACH_TEXT_LIMIT = 2000

export type ErrorCardProps = Readonly<{
  /** 技术原文（折叠展示 + 复制诊断内容） */
  error: string
  /** 面向用户的一句话原因（缺省回落 error） */
  userMessage?: string
  /** 一句话"为什么"（≤60 字，空则不渲染该行） */
  hint?: string
  /** 可执行动作（白名单已在解析层过滤） */
  actions: ErrorAction[]
  /** 错误码（诊断用） */
  errorCode?: string
  /** 事件 id（诊断用） */
  eventId: string
  /** 事件时间戳（秒/毫秒均可，仅展示用） */
  timestamp?: unknown
  /** 末轮用户消息（"换个方式"对话框预填） */
  lastUserMessage?: string
  onRetry?: () => void
  onResume?: () => void
  /** 重新发起：approvalMode='readonly' 时随消息提交只读审批模式 */
  onChangeApproach?: (text: string, approvalMode?: string) => void
  /** P1-3: 展示结构化"换路子"分支（开关关闭时不渲染） */
  approachPresets?: boolean
  className?: string
}>

/**
 * U1 统一失败卡片
 *
 * 结构固定：一句原因 / 一句为什么 / 可点动作 / 折叠技术详情。
 * 纪律：不允许渲染成空态——无可用动作时至少保留"复制诊断"。
 * 动作语义见 docs/spec.md §4.2，前端对未知动作静默丢弃。
 */
export function ErrorCard({
  error,
  userMessage,
  hint,
  actions,
  errorCode,
  eventId,
  timestamp,
  lastUserMessage,
  onRetry,
  onResume,
  onChangeApproach,
  approachPresets = false,
  className,
}: ErrorCardProps) {
  const router = useRouter()
  const { isAdmin } = useAuth()
  const [copied, setCopied] = useState(false)
  const [approachOpen, setApproachOpen] = useState(false)
  const [approachText, setApproachText] = useState('')
  const [approachPreset, setApproachPreset] = useState<ApproachPreset | null>(null)
  const [showTechnical, setShowTechnical] = useState(false)

  const displayText = userMessage || error

  // 无 handler 的动作直接隐藏（不渲染禁用按钮）；adjust_budget 在非管理员时改写行为
  const visibleActions = useMemo(() => {
    const filtered = actions.filter((item) => {
      if (item.action === 'retry_turn') return Boolean(onRetry)
      if (item.action === 'resume_from_here') return Boolean(onResume)
      if (item.action === 'change_approach') return Boolean(onChangeApproach)
      return true
    })
    // 兜底：任何情况下都保留一个可执行动作，避免"只有错误码"的失败空态
    if (filtered.length === 0) {
      return [{ action: 'copy_diagnostics' as ErrorActionName }]
    }
    return filtered
  }, [actions, onRetry, onResume, onChangeApproach])

  const handleCopyDiagnostics = async (successText = '诊断信息已复制') => {
    const page = typeof window !== 'undefined' ? window.location.href : ''
    const at = (() => {
      const raw = typeof timestamp === 'number' ? timestamp : null
      if (raw === null) return new Date().toISOString()
      return new Date(raw < 1e12 ? raw * 1000 : raw).toISOString()
    })()
    const text = [
      `错误码: ${errorCode || 'INTERNAL'}`,
      `事件ID: ${eventId}`,
      `时间: ${at}`,
      `页面: ${page}`,
      `错误详情: ${error}`,
    ].join('\n')
    const ok = await copyTextToClipboard(text)
    if (!ok) {
      toast.error('复制失败,请手动选择文本复制')
      return
    }
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1500)
    toast.success(successText)
  }

  const openApproachDialog = () => {
    setApproachText((lastUserMessage || '').slice(0, 200))
    setApproachPreset(null)
    setApproachOpen(true)
  }

  /** P1-3: 点击结构化分支 → 以原目标为底稿预填文案与审批模式 */
  const applyPreset = (preset: (typeof APPROACH_PRESETS)[number]) => {
    const base = lastUserMessage || approachText.replace(/\n\n（.*）$/, '')
    setApproachPreset(preset.key)
    setApproachText(`${base}${preset.suffix}`.slice(0, APPROACH_TEXT_LIMIT))
  }

  const handleAction = (name: ErrorActionName) => {
    switch (name) {
      case 'retry_turn':
        onRetry?.()
        return
      case 'resume_from_here':
        onResume?.()
        return
      case 'adjust_budget':
        // 非管理员没有额度页入口：只复制诊断并说明"需要自己发给管理员"，
        // 不宣称已通知（系统内没有面向管理员的站内通知通道）
        if (isAdmin) {
          router.push('/admin')
        } else {
          void handleCopyDiagnostics('已复制诊断信息，请把它发给管理员调整额度')
        }
        return
      case 'change_approach':
        openApproachDialog()
        return
      case 'copy_diagnostics':
        void handleCopyDiagnostics()
        return
      case 'open_bot_list':
        router.push('/bots')
        return
      case 'new_session':
        router.push('/')
        return
      default:
        return
    }
  }

  const actionLabel = (item: ErrorAction): string => {
    if (item.label) return item.label
    if (item.action === 'adjust_budget' && !isAdmin) return '复制诊断信息'
    return ACTION_LABELS[item.action] ?? ''
  }

  const submitApproach = () => {
    const text = approachText.trim()
    if (!text) return
    setApproachOpen(false)
    const approvalMode = APPROACH_PRESETS.find((item) => item.key === approachPreset)?.approvalMode
    // 关闭态/未选分支保持与改动前相同的单参调用
    if (approvalMode) onChangeApproach?.(text, approvalMode)
    else onChangeApproach?.(text)
  }

  const timeLabel = (() => {
    if (typeof timestamp !== 'number') return ''
    const ms = timestamp < 1e12 ? timestamp * 1000 : timestamp
    return formatClockTime(ms)
  })()

  return (
    <div className={cn('flex flex-col gap-2 w-full group mt-3', className)}>
      <div className="flex items-center gap-1 text-destructive">
        <CircleAlert size={16} />
        <span className="text-xs font-medium">本轮未完成</span>
      </div>
      <div
        role="alert"
        data-testid="error-card"
        className="rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-sm text-destructive"
      >
        <div className="max-w-none p-0 m-0">
          <MarkdownContent content={displayText} />
        </div>
        {hint && (
          <p className="mt-1.5 text-xs text-destructive/80" data-testid="error-hint">
            为什么：{hint}
          </p>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {visibleActions.map((item) => (
            <button
              key={item.action}
              type="button"
              aria-label={actionLabel(item)}
              onClick={() => handleAction(item.action)}
              className={cn(
                'inline-flex h-8 items-center rounded-md px-3 text-xs transition-colors cursor-pointer',
                item.action === visibleActions[0]?.action
                  ? 'bg-destructive text-destructive-foreground hover:bg-destructive/90'
                  : 'border border-destructive/40 text-destructive hover:bg-destructive/10',
              )}
            >
              {item.action === 'copy_diagnostics' && copied
                ? <CheckIcon size={13} className="mr-1" />
                : null}
              {actionLabel(item)}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => setShowTechnical((v) => !v)}
          aria-expanded={showTechnical}
          className="mt-2 inline-flex items-center gap-1 text-xs text-destructive/70 hover:text-destructive cursor-pointer"
        >
          <ChevronDown
            size={12}
            className={cn('transition-transform', showTechnical && 'rotate-180')}
          />
          技术详情
          {errorCode ? `（${errorCode}）` : ''}
        </button>
        {showTechnical && (
          <div className="mt-1 space-y-1 whitespace-pre-wrap break-words text-xs text-destructive/70">
            <div>{error}</div>
            <div className="font-mono">
              event: {eventId}
              {timeLabel ? ` · ${timeLabel}` : ''}
            </div>
          </div>
        )}
      </div>
      <div className="flex h-6 items-center gap-1 text-xs text-muted-foreground">
        {timeLabel && <span className="tabular-nums">{timeLabel}</span>}
        <button
          type="button"
          onClick={() => void handleCopyDiagnostics()}
          aria-label={copied ? '已复制' : '复制内容'}
          title={copied ? '已复制' : '复制'}
          className="inline-flex size-6 shrink-0 cursor-pointer items-center justify-center rounded-md outline-none transition-colors hover:bg-accent hover:text-foreground"
        >
          {copied ? <CheckIcon size={13} /> : <Copy size={13} />}
        </button>
      </div>

      <Dialog open={approachOpen} onOpenChange={setApproachOpen}>
        <DialogContent>
          <DialogTitle>换个方式重新发起</DialogTitle>
          <p className="mt-1 text-xs text-muted-foreground">
            {APPROACH_PRESETS.find((item) => item.key === approachPreset)?.hint
              ?? '可以缩短或换一种描述，减少无关内容后重新发送。'}
          </p>
          {approachPresets && (
            <div className="mt-3 flex flex-wrap gap-2" data-testid="approach-presets">
              {APPROACH_PRESETS.map((preset) => (
                <button
                  key={preset.key}
                  type="button"
                  aria-pressed={approachPreset === preset.key}
                  data-testid={`approach-preset-${preset.key}`}
                  onClick={() => applyPreset(preset)}
                  className={cn(
                    'h-8 rounded-full border px-3 text-xs transition-colors cursor-pointer',
                    approachPreset === preset.key
                      ? 'border-primary bg-primary/10 text-primary'
                      : 'hover:bg-accent',
                  )}
                >
                  {preset.label}
                </button>
              ))}
            </div>
          )}
          <textarea
            value={approachText}
            onChange={(e) => setApproachText(e.target.value)}
            rows={4}
            aria-label="调整后的任务描述"
            className="mt-3 w-full resize-y rounded-md border bg-background p-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
          <div className="mt-3 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setApproachOpen(false)}
              className="h-8 rounded-md border px-3 text-xs hover:bg-accent cursor-pointer"
            >
              取消
            </button>
            <button
              type="button"
              disabled={!approachText.trim()}
              onClick={submitApproach}
              className="h-8 rounded-md bg-primary px-3 text-xs text-primary-foreground disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer"
            >
              重新发起
            </button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}
