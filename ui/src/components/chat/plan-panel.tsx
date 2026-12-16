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

import { cn } from '@/lib/utils'
import { useState } from 'react'
import { Check, ChevronDown, ChevronUp, Clock, Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { PlanStep } from '@/lib/api/types'
import { sanitizeSandboxPathDisplay } from '@/lib/local/sandbox-path'
import { useI18n } from '@/i18n/provider'

export type PlanPanelProps = Readonly<{
  className?: string
  /** 计划步骤列表（来自事件列表中的 plan 事件） */
  steps?: PlanStep[]
}>

export function PlanPanel({ className, steps: stepsProp = [] }: PlanPanelProps) {
  const { t } = useI18n()
  const [isExpanded, setIsExpanded] = useState(false)
  const togglePanel = () => setIsExpanded(!isExpanded)
  const steps = stepsProp

  if (steps.length === 0) return null

  const completedCount = steps.filter((s) => s.status === 'completed').length
  const totalCount = steps.length

  // 折叠状态下优先展示当前正在执行的步骤，其次展示最后一个未完成步骤，最后回退到第一步
  const currentStep =
    steps.find((s) => s.status === 'running') ??
    steps.find((s) => s.status !== 'completed') ??
    steps[0]

  return (
    <div className={cn('bg-card rounded-xl border', className)}>
      {/* 折叠状态 */}
      {!isExpanded && <div
        className="flex flex-row items-start justify-between pr-3 relative clickable cursor-pointer rounded-xl"
        onClick={togglePanel}
        >
        {/* 左侧的最新计划 */}
        <div className="flex-1 min-w-0 relative overflow-hidden">
          <div className="w-full h-9">
            <div className="flex items-center justify-center gap-2.5 w-full px-4 py-2 truncate text-muted-foreground">
              <Clock size={16} />
              <div className="flex flex-col w-full gap-0.5 truncate">
                <div className="text-sm truncate">
                  {currentStep?.description ?? t('chat.plan.noSteps')}
                </div>
              </div>
            </div>
          </div>
        </div>
        {/* 右侧操作按钮&步骤信息 */}
        <div className="flex h-full justify-center gap-2 flex-shrink-0 items-center py-2.5">
          <span className="text-xs text-muted-foreground">
            {completedCount} / {totalCount}
          </span>
          <ChevronUp className="text-foreground" size={16} />
        </div>
      </div>}
      {/* 展开状态 */}
      {isExpanded && (
        <div className="flex flex-col py-4 rounded-xl">
          <div className="flex px-4 mb-4 w-full">
            <div className="flex items-start ml-auto">
              <div className="flex items-center justify-center gap-2">
                <Button
                  onClick={togglePanel}
                  variant="ghost"
                  size="icon-xs"
                  className="cursor-pointer"
                >
                  <ChevronDown className="text-muted-foreground" size={16} />
                </Button>
              </div>
            </div>
          </div>
          <div className="px-4">
            <div className="bg-muted rounded-lg px-2 py-3">
              <div className="flex justify-between w-full px-4">
                <span className="text-foreground font-bold">{t('chat.plan.progress')}</span>
                <div className="flex items-center gap-3">
                  <span className="text-xs text-muted-foreground">
                    {completedCount} / {totalCount}
                  </span>
                </div>
              </div>
              <div className="max-h-[min(calc(100vh-360px),400px)] overflow-y-auto">
                {steps.map((step) => (
                <div
                  key={step.id}
                  className={cn(
                    "flex items-center text-sm gap-2.5 w-full px-4 py-2 truncate",
                    step.status === 'running' ? 'text-foreground' : 'text-muted-foreground'
                  )}
                >
                  {step.status === 'completed' ? (
                    <Check size={16} className="relative top-0.5 flex-shrink-0 text-muted-foreground" />
                  ) : step.status === 'running' ? (
                    <Loader2 size={16} className="relative top-0.5 flex-shrink-0 animate-spin" />
                  ) : (
                    <Clock size={16} className="relative top-0.5 flex-shrink-0" />
                  )}
                  <div className="flex flex-col w-full truncate">
                    <div className="text-sm truncate">{sanitizeSandboxPathDisplay(step.description)}</div>
                  </div>
                </div>
              ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}