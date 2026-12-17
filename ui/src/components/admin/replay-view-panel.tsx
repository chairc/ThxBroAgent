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

import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import { deferTask } from '@/lib/ui/defer'
import { Loader2, ChevronDown, ChevronRight, CircleAlert } from 'lucide-react'
import { sessionApi } from '@/lib/api'
import type { ReplayRound, ReplayView } from '@/lib/api/types'
import { cn } from '@/lib/utils'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'

/** 步骤状态徽标样式(与 PlanPanel 状态色对齐) */
const STEP_STATUS_STYLE: Record<string, string> = {
  completed: 'bg-emerald-500/10 text-emerald-600',
  failed: 'bg-destructive/10 text-destructive',
  started: 'bg-blue-500/10 text-blue-600',
  async_waiting: 'bg-amber-500/10 text-amber-600',
}

function StepStatusBadge({ status }: { status: string }) {
  const cls = STEP_STATUS_STYLE[status] || 'bg-muted text-muted-foreground'
  return (
    <span className={cn('rounded px-1.5 py-0.5 text-[11px] font-medium', cls)}>
      {status || 'unknown'}
    </span>
  )
}

/** 工具成败标记: ✓/✗/进行中(空) */
function ToolCallItem({
  tool,
  index,
}: {
  tool: { tool_name: string; parallel_batch?: number | null; success?: boolean | null }
  index?: number
}) {
  const { enabled: motionEnabled } = useMotion()
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded bg-muted px-1.5 py-0.5 text-[11px] font-mono',
        motionEnabled && index !== undefined && 'motion-list-item',
      )}
      style={
        motionEnabled && index !== undefined
          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
          : undefined
      }
    >
      {tool.success === true ? '✓' : tool.success === false ? '✗' : '·'}
      {tool.tool_name}
      {tool.parallel_batch != null && tool.parallel_batch >= 2 && (
        <span className="text-muted-foreground">×{tool.parallel_batch}</span>
      )}
    </span>
  )
}

/** 单轮次折叠卡片: 用户消息摘要+耗时+步骤组(工具链)+最终回复 */
function RoundCard({ round, index }: { round: ReplayRound; index: number }) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [open, setOpen] = useState(false)
  const toolTotal =
    round.steps.reduce((acc, s) => acc + s.tool_call_count, 0) +
    round.ungrouped_tools.length

  return (
    <div
      className={cn('rounded-xl border bg-card', motionEnabled && 'motion-list-item')}
      style={
        motionEnabled
          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
          : undefined
      }
    >
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full cursor-pointer items-center gap-2 px-3 py-2.5 text-left"
      >
        {open ? <ChevronDown className="size-4 shrink-0" /> : <ChevronRight className="size-4 shrink-0" />}
        <span className="shrink-0 rounded bg-primary/10 px-1.5 py-0.5 text-[11px] font-semibold text-primary">
          R{round.round_index}
        </span>
        <span className="min-w-0 flex-1 truncate text-sm text-foreground" title={round.user_message}>
          {round.user_message || t('admin.release.replay.noUserMessage')}
        </span>
        <span className="shrink-0 text-xs text-muted-foreground">
          {t('admin.release.replay.roundMeta', {
            duration: Math.round(round.duration_seconds),
            events: round.event_count,
            tools: toolTotal,
          })}
        </span>
      </button>

      {open && (
        <div className={cn('flex flex-col gap-3 border-t px-4 py-3', motionEnabled && 'motion-fade-up')}>
          {round.plan_title && (
            <p className="text-xs text-muted-foreground">
              {t('admin.release.replay.planMeta', {
                title: round.plan_title,
                count: round.plan_steps_count,
              })}
            </p>
          )}
          {round.steps.map((step, stepIndex) => (
            <div
              key={step.step_id}
              className={cn('flex flex-col gap-1.5', motionEnabled && 'motion-list-item')}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(stepIndex, 7)) } as CSSProperties)
                  : undefined
              }
            >
              <div className="flex items-center gap-2">
                <StepStatusBadge status={step.status} />
                <span className="min-w-0 flex-1 truncate text-sm" title={step.description}>
                  {step.description || t('admin.release.replay.stepFallback', { id: step.step_id })}
                </span>
              </div>
              {step.tools.length > 0 && (
                <div className={cn('flex flex-wrap gap-1 pl-6', motionEnabled && 'motion-fade-up')}>
                  {step.tools.map((tool, i) => (
                    <ToolCallItem key={i} tool={tool} index={i} />
                  ))}
                </div>
              )}
            </div>
          ))}
          {round.ungrouped_tools.length > 0 && (
            <div className="flex flex-col gap-1">
              <p className="text-xs text-muted-foreground">{t('admin.release.replay.roundTools')}</p>
              <div className={cn('flex flex-wrap gap-1', motionEnabled && 'motion-fade-up')}>
                {round.ungrouped_tools.map((tool, i) => (
                  <ToolCallItem key={i} tool={tool} index={i} />
                ))}
              </div>
            </div>
          )}
          {round.error_summary && (
            <p className="flex items-center gap-1.5 text-xs text-destructive">
              <CircleAlert className="size-3.5 shrink-0" />
              {round.error_summary}
            </p>
          )}
          {(round.thinking_event_count > 0 || round.heartbeat_event_count > 0 || round.wait_handles > 0) && (
            <p className="text-xs text-muted-foreground">
              {[
                round.thinking_event_count > 0 &&
                  t('admin.release.replay.thinking', { count: round.thinking_event_count }),
                round.heartbeat_event_count > 0 &&
                  t('admin.release.replay.heartbeat', { count: round.heartbeat_event_count }),
                round.wait_handles > 0 &&
                  t('admin.release.replay.asyncWait', { count: round.wait_handles }),
              ]
                .filter(Boolean)
                .join(' · ')}
            </p>
          )}
          {round.final_reply && (
            <p className="whitespace-pre-wrap rounded-md bg-muted/60 px-3 py-2 text-sm leading-relaxed">
              {round.final_reply}
            </p>
          )}
        </div>
      )}
    </div>
  )
}

/**
 * S2复盘聚合视图面板(管理端审计)
 *
 * 将事件流按"轮次→步骤→工具调用"聚合展示: 快速定位哪一步耗时/失败/调了什么工具;
 * 完整率指示 grouped=total(心跳/思考以计数收纳)。
 */
export function ReplayViewPanel({ sessionId }: { sessionId: string }) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [view, setView] = useState<ReplayView | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // 请求序号: 会话切换/重试时丢弃先前请求的迟到响应,避免旧会话视图覆盖新结果
  const requestSeqRef = useRef(0)

  const load = useCallback(async () => {
    const seq = ++requestSeqRef.current
    setLoading(true)
    setError(null)
    try {
      const data = await sessionApi.getReplayView(sessionId)
      if (seq !== requestSeqRef.current) return
      setView(data)
    } catch (err) {
      if (seq !== requestSeqRef.current) return
      setError(err instanceof Error ? err.message : t('admin.release.replay.loadFailed'))
    } finally {
      if (seq === requestSeqRef.current) setLoading(false)
    }
  }, [sessionId, t])

  useEffect(() => {
    deferTask(load)
  }, [load])

  if (loading) {
    return (
      <div className="flex h-40 items-center justify-center text-sm text-muted-foreground">
        <Loader2 className="mr-2 size-4 animate-spin" />
        {t('admin.release.replay.loading')}
      </div>
    )
  }
  if (error) {
    return (
      <div className="flex h-40 flex-col items-center justify-center gap-2 text-sm text-destructive">
        {error}
        <button type="button" className="cursor-pointer text-xs underline" onClick={() => void load()}>
          {t('common.retry')}
        </button>
      </div>
    )
  }
  if (!view) return null

  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-muted-foreground">
        {t('admin.release.replay.summary', {
          events: view.total_events,
          rounds: view.rounds.length,
        })}
        {view.preamble_event_count > 0 &&
          ` · ${t('admin.release.replay.preamble', { count: view.preamble_event_count })}`}
        {view.grouped_events !== view.total_events && (
          <span className="ml-2 text-destructive">
            {t('admin.release.replay.completenessAnomaly', {
              grouped: view.grouped_events,
              total: view.total_events,
            })}
          </span>
        )}
      </p>
      {view.rounds.length === 0 ? (
        <p className={cn('py-8 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('admin.release.replay.empty')}</p>
      ) : (
        <div className={cn('flex flex-col gap-3', motionEnabled && 'motion-fade-up')}>
          {view.rounds.map((round, index) => (
            <RoundCard key={round.round_index} round={round} index={index} />
          ))}
        </div>
      )}
    </div>
  )
}
