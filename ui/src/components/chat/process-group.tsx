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

import { useEffect, useState } from 'react'
import { ChevronDown, ListChecks } from 'lucide-react'
import { cn } from '@/lib/utils'
import { useI18n } from '@/i18n/provider'
import { CollapsibleBlock } from '@/components/chat/collapsible-block'

export type ProcessGroupProps = Readonly<{
  /** 被折叠的中间回复条数(不含最终总结) */
  replyCount: number
  /** 被折叠的步骤数 */
  stepCount: number
  /** 该轮已结束(历史轮次/会话完成): 若用户曾展开则自动收起 */
  defaultCollapsed?: boolean
  /** 该轮是否正在执行: 折叠标题的亮光动效仅执行中显示 */
  executing?: boolean
  className?: string
  children: React.ReactNode
}>

/**
 * 多轮回复的总折叠条
 *
 * 同一轮提问内 Agent 产出多条回复时, 只保留最后一条总结性回复,
 * 其余过程内容(中间回复、思考、步骤、工具)统一收进这条总折叠条。
 * 默认折叠(执行中也收起), 用户可手动展开; 折叠/展开复用 CollapsibleBlock 的过渡动画。
 */
export function ProcessGroup({
  replyCount,
  stepCount,
  defaultCollapsed = false,
  executing = false,
  className,
  children,
}: ProcessGroupProps) {
  // 默认收起, 由用户手动展开
  const [expanded, setExpanded] = useState(false)
  const { t } = useI18n()

  // 轮次结束(历史轮次或会话完成)后自动收起用户展开的内容
  useEffect(() => {
    if (defaultCollapsed) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 轮次结束自动收起的状态过渡,属合法模式
      setExpanded(false)
    }
  }, [defaultCollapsed])

  const metaParts: string[] = []
  if (replyCount > 0) metaParts.push(t('chat.processGroup.replies', { count: replyCount }))
  if (stepCount > 0) metaParts.push(t('chat.processGroup.steps', { count: stepCount }))
  const meta = metaParts.join(' · ')

  return (
    <div className={cn('flex flex-col mt-3', className)}>
      {/* 总折叠条标题: 折叠态高光从左到右循环扫过 */}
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
          {/* 执行过程图标: 执行中主题色高亮, 其余为弱化色 */}
          <span
            className={cn(
              'flex size-[18px] flex-shrink-0 items-center justify-center rounded-full border',
              executing
                ? 'border-primary/25 bg-primary/10 text-primary'
                : 'border-border bg-muted text-muted-foreground',
            )}
          >
            <ListChecks size={11} />
          </span>
          <span className={cn('truncate', !expanded && executing && 'thought-label-sweep')}>{t('chat.processGroup.title')}</span>
          {meta && (
            <span className="flex-shrink-0 rounded-full bg-muted px-1.5 py-0.5 text-[11px] leading-none text-muted-foreground">
              {meta}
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
      <CollapsibleBlock expanded={expanded}>
        <div className="flex">
          <div className="w-6 relative flex-shrink-0">
            <div className="absolute left-[7px] top-2 bottom-0 w-[1px] border-l border-dashed border-border" />
          </div>
          {/* 内容区上下留白, 避免展开后与总折叠条标题贴得太近 */}
          <div className="flex flex-col flex-1 min-w-0 pt-2 pb-2 pr-1 [&>*:first-child]:mt-0">{children}</div>
        </div>
      </CollapsibleBlock>
    </div>
  )
}
