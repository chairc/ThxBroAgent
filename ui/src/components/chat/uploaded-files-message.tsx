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
import { FileDown, FileText } from 'lucide-react'
import type { SessionFile } from '@/lib/api/types'
import type { AttachmentFile, UploadedFileRef } from '@/lib/session/session-events'
import { useI18n } from '@/i18n/provider'

export type UploadedFilesMessageProps = Readonly<{
  className?: string
  files: UploadedFileRef[]
  /** 会话文件真相源: 按filepath解析交付附件的文件实体(预览/下载) */
  sessionFiles?: SessionFile[]
  onFileClick?: (file: AttachmentFile) => void
  onViewAllFiles?: () => void
}>

const CARD_WIDTH = 280
const CARD_HEIGHT = 72

/** 路径匹配键: 反斜杠归一为正斜杠+小写(交付登记filepath为正斜杠形式) */
function pathKey(p: string): string {
  return p.replace(/\\/g, '/').toLowerCase()
}

/**
 * web会话交付附件卡片行(BE): Agent经local_upload_file上传为本会话
 * 附件的文件, 点击按filepath从会话文件真相源解析实体并打开预览/下载
 * (与attachments卡片同链路); 列表尚未回显时回退打开文件面板。
 */
export function UploadedFilesMessage({
  className,
  files,
  sessionFiles,
  onFileClick,
  onViewAllFiles,
}: UploadedFilesMessageProps) {
  const { t } = useI18n()
  if (files.length === 0) return null

  const resolveFile = (ref: UploadedFileRef): AttachmentFile | null => {
    const key = pathKey(ref.path)
    const matched = (sessionFiles || []).find(
      (f) => typeof f.filepath === 'string' && pathKey(f.filepath) === key,
    )
    if (!matched) return null
    return {
      id: matched.id,
      filename: matched.filename,
      extension: matched.extension,
      size: matched.size,
      filepath: matched.filepath,
      sync_status: matched.sync_status,
      last_error: matched.last_error,
    }
  }

  const handleClick = (ref: UploadedFileRef) => {
    const resolved = resolveFile(ref)
    if (resolved && onFileClick) {
      onFileClick(resolved)
      return
    }
    // 真相源尚未回显(列表刷新竞态/历史数据): 打开文件面板由用户直接下载
    onViewAllFiles?.()
  }

  return (
    <div className={cn('mt-3', className)}>
      <div className="flex items-center gap-3 flex-wrap max-w-[600px]">
        {files.map((f) => (
          <button
            key={f.path}
            type="button"
            onClick={() => handleClick(f)}
            title={t('chat.uploadedFiles.openTitle', { path: f.path })}
            aria-label={t('chat.uploadedFiles.downloadAria', { name: f.filename })}
            className="flex items-center gap-3 rounded-lg border border-border bg-card p-3 flex-shrink-0 cursor-pointer hover:bg-accent transition-colors text-left"
            style={{ width: CARD_WIDTH, height: CARD_HEIGHT }}
          >
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-success-100 dark:bg-success-950/40 text-success-600 dark:text-success-400">
              <FileText size={18} />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-semibold text-foreground truncate">{f.filename}</p>
              <p className="text-xs text-muted-foreground mt-0.5 truncate">
                {t('chat.uploadedFiles.cardHint')}
              </p>
            </div>
            <FileDown size={16} className="shrink-0 text-muted-foreground" />
          </button>
        ))}
      </div>
    </div>
  )
}
