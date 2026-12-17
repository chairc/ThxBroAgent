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

import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  PlayCircle,
  XCircle,
  type LucideIcon,
} from 'lucide-react'

import { resolveSessionStatusMeta, type SessionStatusTone } from '@/lib/labels/session-status'

/** 语义色 → 样式/图标: 账本三视图共用, 词表见 session-status.ts */
const TONE_META: Record<SessionStatusTone, { className: string; icon: LucideIcon; spin: boolean }> = {
  active: { className: 'text-success-600 bg-success-500/10', icon: Loader2, spin: true },
  waiting: { className: 'text-warning-600 bg-warning-500/10', icon: AlertCircle, spin: false },
  pending: { className: 'text-muted-foreground bg-muted', icon: PlayCircle, spin: true },
  done: { className: 'text-muted-foreground bg-muted', icon: CheckCircle2, spin: false },
  failed: { className: 'text-destructive bg-destructive/10', icon: XCircle, spin: false },
}

export function SessionStatusBadge({ status }: { status?: string | null }) {
  const { label, tone } = resolveSessionStatusMeta(status)
  const meta = TONE_META[tone]
  const Icon = meta.icon
  return (
    <span className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-xs ${meta.className}`}>
      <Icon className={`h-3 w-3 ${meta.spin ? 'animate-spin' : ''}`} />
      {label}
    </span>
  )
}
