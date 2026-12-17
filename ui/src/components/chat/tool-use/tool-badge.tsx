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

import { CheckCircle2, Loader2, XCircle, type LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { ToolRunStatus } from './utils'

export type ToolBadgeProps = Readonly<{
  icon: LucideIcon
  label: string
  /** 工具执行状态: 执行中转圈 / 成功对勾 / 失败叉号 */
  status?: ToolRunStatus | null
  onClick?: () => void
}>

/** 卡片右侧的执行状态图标 */
function StatusIcon({ status }: { status: ToolRunStatus }) {
  if (status === 'running') {
    return <Loader2 size={13} className="shrink-0 animate-spin text-primary" />
  }
  if (status === 'failed') {
    return <XCircle size={13} className="shrink-0 text-destructive" />
  }
  return <CheckCircle2 size={13} className="shrink-0 text-success-600 dark:text-success-400" />
}

export function ToolBadge({ icon: Icon, label, status, onClick }: ToolBadgeProps) {
  return (
    <div
      role={onClick ? 'button' : undefined}
      tabIndex={onClick ? 0 : undefined}
      onClick={onClick}
      onKeyDown={onClick ? (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onClick() } } : undefined}
      className={cn(
        'inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 border bg-muted text-foreground text-sm w-fit max-w-full min-w-0 transition-colors',
        onClick && 'cursor-pointer hover:bg-accent',
        status === 'failed' ? 'border-destructive/35' : 'border-border',
      )}
    >
      <span className="shrink-0 flex items-center justify-center text-muted-foreground">
        <Icon size={16} className="shrink-0" />
      </span>
      <span className="truncate max-w-[480px]">{label}</span>
      {status && <StatusIcon status={status} />}
    </div>
  )
}
