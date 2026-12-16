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

import { useEffect, useRef, useState } from 'react'
import { cn } from '@/lib/utils'
import { Brain, ChevronDown } from 'lucide-react'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { CollapsibleBlock } from '@/components/chat/collapsible-block'
import { useI18n } from '@/i18n/provider'
import type { ChatMessage } from '@/lib/api/types'

/**
 * ThoughtBlock 思考过程折叠块（多段合并版）
 *
 * 将同一对话轮次内的所有 LLM 思考段(reasoning_content)合并为单个可折叠块,
 * 解决多段思考碎片化问题(一个会话可能产生 30+ 段思考)。
 *
 * 展示策略:
 * - 标题行与 StepBlock 视觉对齐(轻量无框行, text-sm, hover bg)
 * - 多段思考按时间序排列, 段间有分隔线, 固定高度可滚动(max-h-[200px])
 * - 默认折叠: 无论流式/执行中/历史回放, 初始均为折叠态, 由用户手动展开
 * - 已完成非活跃(!isActive && !isStreaming && hasFollowingAction): 若用户曾展开, 自动收起
 * - 执行中折叠标题显示亮光轮播动效
 *
 * 展开内容用树形左虚线缩进(对齐 StepBlock 的 tools 展开风格)。
 */
export type ThoughtBlockProps = Readonly<{
  /** 同一轮次的所有思考段(按时间序,由 eventsToTimeline 合并) */
  data: ChatMessage[]
  /** 该 thought 块之后是否存在 step/tool/assistant 项(由父组件计算)。
   *  true=思考阶段已结束、行动已开始,若用户曾展开则自动收起 */
  hasFollowingAction?: boolean
  /** 是否为运行中会话的当前活跃思考块(最后一个 thought 项)。
   *  活跃块在思考阶段结束时不会被自动收起 */
  isActive?: boolean
  /** 标题覆盖文案: 缺省"已深度思考", 可由父组件按场景覆盖 */
  headerLabel?: string
  /** 整轮执行已结束(会话完成): 强制折叠所有思考过程, 只保留最终输出 */
  processCompleted?: boolean
  /** 该轮是否正在执行: 折叠标题的亮光动效仅执行中显示 */
  executing?: boolean
  className?: string
}>

export function ThoughtBlock({ data, hasFollowingAction = false, isActive = false, headerLabel, processCompleted = false, executing = false, className }: ThoughtBlockProps) {
  const { t } = useI18n()
  const segments = data
  // 流式判定: 以最后一段(最新段)为准——其仍在流式输出(is_streaming 且未收到
  // is_final)即视为流式中,据此驱动自动滚动与防折叠。
  // - 多轮 ReAct 迭代: 前轮思考段(is_final)与当前轮流式段(is_streaming)按事件
  //   顺序共存于同一块,不能因存在 is_final 段否定整块,否则流式自动滚动失效、
  //   流式中被 hasFollowingAction 误折叠;
  // - 替换失败兜底: 旧流式段在前、is_final 段在后时,最后一段为 is_final,
  //   整块视为已完成(与 eventsToTimeline 的 is_final 替换兜底语义一致)。
  const lastSegment = segments[segments.length - 1]
  const isStreaming = lastSegment?.is_streaming === true && lastSegment?.is_final !== true
  const segmentCount = segments.length
  const totalChars = segments.reduce((n, s) => n + (s.message?.length ?? 0), 0)

  // 折叠框默认收起(执行中也保持折叠, 由用户手动展开)
  const [expanded, setExpanded] = useState(false)
  const scrollRef = useRef<HTMLDivElement>(null)

  // 自动收起: 仅非活跃且非流式 + 后续行动出现时收起(用户手动展开过的块)
  // - 活跃思考块(isActive=true): 保持用户当前展开状态,不自动收起
  // - 流式中(isStreaming=true): 保持用户当前展开状态
  useEffect(() => {
    if (!isActive && !isStreaming && hasFollowingAction) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 用户展开后思考阶段结束自动收起的状态过渡,属合法模式
      setExpanded(false)
    }
  }, [isStreaming, hasFollowingAction, isActive])

  // 整轮执行结束(会话完成): 无视活跃/流式状态, 强制折叠所有思考过程,
  // 对话区只保留最终输出(所有折叠均走 CollapsibleBlock 的过渡动画)
  useEffect(() => {
    if (processCompleted) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 执行结束统一收起的合法过渡
      setExpanded(false)
    }
  }, [processCompleted])

  // 流式时始终自动滚到底部(展示最新思考内容)
  useEffect(() => {
    if (!isStreaming || !expanded || !scrollRef.current) return
    const el = scrollRef.current
    // 用 requestAnimationFrame 确保 DOM 渲染完成后再滚动
    requestAnimationFrame(() => {
      el.scrollTop = el.scrollHeight
    })
  }, [isStreaming, expanded, segments])

  // 标题文案: 缺省"已深度思考",会话状态行场景由父组件覆盖(流式状态仅通过旋转图标体现)
  const headerText = headerLabel ?? t('chat.thought.defaultHeader')

  // 字数显示: 超 1000 字显示 k 单位
  const charsLabel =
    totalChars > 1000 ? `${(totalChars / 1000).toFixed(1)}k` : t('chat.thought.chars', { count: totalChars })

  // 紧凑的元信息: 段数 + 字数(仅完成态显示)
  const metaLabel = !isStreaming && totalChars > 0
    ? segmentCount > 1 ? t('chat.thought.segmentMeta', { count: segmentCount, chars: charsLabel }) : charsLabel
    : null

  return (
    <div className={cn('flex flex-col mt-3', className)}>
      {/* 紧凑标题行(对齐 StepBlock 风格: 无框, text-sm, hover bg) */}
      <div
        role="button"
        tabIndex={0}
        onClick={() => setExpanded((prev) => !prev)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            setExpanded((prev) => !prev)
          }
        }}
        className="text-sm w-full cursor-pointer flex gap-2 items-center truncate text-muted-foreground rounded-md hover:bg-accent transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <div className="flex flex-row gap-2 items-center truncate min-w-0 flex-1">
          {/* 思考状态图标: 执行中主题色高亮, 其余为弱化色 */}
          <span
            className={cn(
              'flex size-[18px] flex-shrink-0 items-center justify-center rounded-full border',
              executing
                ? 'border-primary/25 bg-primary/10 text-primary'
                : 'border-border bg-muted text-muted-foreground',
            )}
          >
            <Brain size={11} />
          </span>
          {/* 折叠态标题: 仅执行中显示高光从左到右循环扫过(展开/非执行时段不显示) */}
          <span className={cn('truncate', !expanded && executing && 'thought-label-sweep')}>{headerText}</span>
          {metaLabel && (
            <span className="flex-shrink-0 rounded-full bg-muted px-1.5 py-0.5 text-[11px] leading-none text-muted-foreground">
              {metaLabel}
            </span>
          )}
        </div>
        <ChevronDown
          className={cn(
            'size-4 flex-shrink-0 text-muted-foreground transition-transform duration-200',
            expanded && 'rotate-180'
          )}
        />
      </div>
      {/* 展开内容: 树形左虚线缩进(对齐 StepBlock tools 展开风格), 展开/收起均有高度过渡 */}
      <CollapsibleBlock expanded={expanded && totalChars > 0}>
        <div className="flex">
          <div className="w-6 relative flex-shrink-0">
            <div className="absolute left-[7px] top-2 bottom-0 w-[1px] border-l border-dashed border-border" />
          </div>
          <div
            ref={scrollRef}
            className="flex-1 min-w-0 pt-2 max-h-[200px] overflow-y-auto pb-2"
          >
            {segments.map((seg, idx) => {
              const content = seg.message ?? ''
              if (!content) return null
              return (
                <div
                  key={idx}
                  className={cn(idx > 0 && 'mt-2 border-t border-border/50 pt-2')}
                >
                  {segmentCount > 1 && (
                    <div className="text-xs text-muted-foreground mb-1 select-none">{t('chat.thought.segment', { index: idx + 1 })}</div>
                  )}
                  <MarkdownContent content={content}  muted={true}  className="italic" />
                </div>
              )
            })}
          </div>
        </div>
      </CollapsibleBlock>
    </div>
  )
}
