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

import { cn, formatFileSize } from '@/lib/utils'
import { AlertCircle, FileSearch, FileText } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { getSyncBadge } from '@/lib/files/sync-status'
import { useI18n } from '@/i18n/provider'
import type { AttachmentFile } from '@/lib/session/session-events'

export type AttachmentsMessageProps = Readonly<{
  className?: string
  role: 'user' | 'assistant'
  files: AttachmentFile[]
  onViewAllFiles?: () => void
  onFileClick?: (file: AttachmentFile) => void
}>

const CARD_WIDTH = 280
const CARD_HEIGHT = 72

function FileCard({
  file,
  sizeLabel,
  role,
  onClick,
}: {
  file: AttachmentFile
  index: number
  sizeLabel: string
  role: 'user' | 'assistant'
  onClick?: () => void
}) {
  const { t } = useI18n()
  const badge = getSyncBadge(file)
  const lost = file.sync_status === 'LOST' || file.sync_status === 'FAILED'
  return (
    <div
      className={cn(
        'flex items-center gap-3 rounded-lg border border-border bg-card p-3 flex-shrink-0 cursor-pointer hover:bg-accent transition-colors',
        role === 'user' && 'bg-card',
        lost && 'opacity-70'
      )}
      style={{ width: CARD_WIDTH, height: CARD_HEIGHT }}
      role="button"
      tabIndex={0}
      onClick={onClick}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          onClick?.()
        }
      }}
      title={lost ? (file.last_error || t('chat.attachments.fileReclaimed')) : undefined}
    >
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-info-100 dark:bg-info-950/40 text-info-600 dark:text-info-400">
        {lost ? <AlertCircle size={18} /> : <FileText size={18} />}
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-sm font-semibold text-foreground truncate">
          {file.filename}
        </p>
        <p className="text-xs text-muted-foreground mt-0.5 flex items-center gap-1">
          <span className="truncate">
            {file.extension} · {sizeLabel}
          </span>
          {badge && (
            <span
              className={cn('inline-flex items-center gap-0.5 shrink-0', badge.className)}
              title={badge.title}
            >
              <badge.Icon size={11} className={badge.spin ? 'animate-spin' : ''} />
              {badge.label}
            </span>
          )}
        </p>
      </div>
    </div>
  )
}

export function AttachmentsMessage({
  className,
  role,
  files,
  onViewAllFiles,
  onFileClick,
}: AttachmentsMessageProps) {
  const { t } = useI18n()
  const sizeLabel = (f: AttachmentFile) =>
    f.sizeLabel ?? formatFileSize(f.size)

  if (role === 'user') {
    return (
      <div
        className={cn(
          'flex flex-col flex-wrap gap-2 items-end justify-end',
          className
        )}
      >
        <div className="flex gap-2 flex-wrap max-w-[568px] justify-end">
          {files.map((file, index) => (
            <FileCard
              key={file.id ? `${file.id}-${index}` : `file-${index}`}
              file={file}
              index={index}
              sizeLabel={sizeLabel(file)}
              role="user"
              onClick={() => onFileClick?.(file)}
            />
          ))}
        </div>
      </div>
    )
  }

  return (
    <div
      className={cn('flex flex-col justify-start', className)}
    >
      <div className="flex items-center gap-3 flex-wrap max-w-[600px]">
        {files.map((file, index) => (
          <FileCard
            key={file.id ? `${file.id}-${index}` : `file-${index}`}
            file={file}
            index={index}
            sizeLabel={sizeLabel(file)}
            role="assistant"
            onClick={() => onFileClick?.(file)}
          />
        ))}
        {onViewAllFiles && (
          <Button
            variant="outline"
            size="sm"
            className="shrink-0 py-2 px-3 border border-border bg-card hover:bg-accent text-muted-foreground gap-2 rounded-lg cursor-pointer"
            style={{ width: CARD_WIDTH, height: CARD_HEIGHT }}
            onClick={onViewAllFiles}
          >
            <FileSearch size={18} className="shrink-0" />
            <span className="text-sm whitespace-nowrap">
              {t('chat.attachments.viewAll')}
            </span>
          </Button>
        )}
      </div>
    </div>
  )
}