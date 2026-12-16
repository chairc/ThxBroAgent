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

import { useState } from 'react'
import { AlertTriangle, ChevronDown, ChevronRight, Loader2, Users } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type {
  GroupCollaboration,
  GroupMemberRun,
  GroupMemberRunStatus,
} from '@/lib/chat/group-collaboration'

const STATUS_LABEL_KEY: Record<GroupMemberRunStatus, MessageKey> = {
  idle: 'chat.status.idle',
  running: 'chat.status.running',
  completed: 'chat.status.completed',
  failed: 'chat.status.failed',
  unfinished: 'chat.status.unfinished',
}

const STATUS_VARIANT: Record<
  GroupMemberRunStatus,
  'default' | 'secondary' | 'outline' | 'destructive'
> = {
  idle: 'outline',
  running: 'secondary',
  completed: 'secondary',
  failed: 'destructive',
  unfinished: 'outline',
}

function StatusIcon({ status }: { status: GroupMemberRunStatus }) {
  if (status === 'running') {
    return <Loader2 className="h-3.5 w-3.5 animate-spin motion-reduce:animate-none" />
  }
  if (status === 'failed') {
    return <AlertTriangle className="h-3.5 w-3.5" />
  }
  return null
}

function MemberRow({ member }: { member: GroupMemberRun }) {
  const { t } = useI18n()
  const failed = member.status === 'failed'
  return (
    <div className="flex items-start gap-2 px-3 py-2">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-1.5 text-sm">
          <span className="font-medium">{member.name}</span>
          <span className="text-xs text-muted-foreground">
            {member.role === 'coordinator'
              ? t('chat.group.role.coordinator')
              : t('chat.group.role.member')}
          </span>
          <Badge variant={STATUS_VARIANT[member.status]} className="gap-1">
            <StatusIcon status={member.status} />
            {t(STATUS_LABEL_KEY[member.status])}
          </Badge>
        </div>
        <p className="mt-0.5 text-xs text-muted-foreground">{member.reason}</p>
        {failed && (
          <div className="mt-1.5 rounded-lg border border-destructive/40 bg-destructive/5 p-2 text-xs text-destructive">
            <div className="flex items-center gap-1 font-medium">
              <AlertTriangle className="h-3.5 w-3.5" />
              {t('chat.group.failureReason')}
            </div>
            <p className="mt-1 whitespace-pre-wrap break-words text-destructive/80">
              {member.error || t('chat.group.failureFallback')}
            </p>
          </div>
        )}
        {member.status === 'unfinished' && member.error && (
          <p className="mt-1 text-xs text-muted-foreground">{member.error}</p>
        )}
      </div>
    </div>
  )
}

/**
 * U8 群 Bot 协作面板
 *
 * 展示本轮每个成员"为什么被触发 / 是否还在等 / 失败原因"，
 * 失败块复用 U1 错误卡片的视觉（destructive 边框 + 浅底 + 失败原因）。
 */
export function GroupCollaborationPanel({
  collaboration,
}: {
  collaboration: GroupCollaboration
}) {
  const [open, setOpen] = useState(true)
  const { t } = useI18n()

  if (collaboration.members.length === 0) return null

  const hasProblem =
    collaboration.failed.length > 0 ||
    collaboration.members.some((member) => member.status === 'unfinished')

  return (
    <div className="rounded-lg border bg-card">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm cursor-pointer"
      >
        {open ? (
          <ChevronDown className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
        )}
        <Users className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
        <span className="min-w-0 flex-1 truncate font-medium">{t('chat.group.title')}</span>
        <span
          className={`shrink-0 text-xs ${
            hasProblem ? 'text-destructive' : 'text-muted-foreground'
          }`}
        >
          {collaboration.summary}
        </span>
      </button>
      {open && (
        <div className="divide-y border-t">
          {collaboration.members.map((member) => (
            <MemberRow key={member.botId} member={member} />
          ))}
        </div>
      )}
    </div>
  )
}
