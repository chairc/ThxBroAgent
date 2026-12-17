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
import { FileText, FolderOpen } from 'lucide-react'
import { toast } from 'sonner'
import { isDesktopClient } from '@/lib/local/local-scope'
import { useI18n } from '@/i18n/provider'
import type { LocalFileRef } from '@/lib/session/session-events'

export type LocalFilesMessageProps = Readonly<{
  className?: string
  files: LocalFileRef[]
}>

const CARD_WIDTH = 280
const CARD_HEIGHT = 72

/**
 * 桌面会话本机交付文件卡片行(AQ): Agent经local_open_file在用户桌面
 * 打开过的文件, 提供一键快速打开入口(壳侧shell.openPath, 同双击文件)。
 *
 * 浏览器上下文不渲染(本机文件对远程用户无意义); 壳版本过旧无桥接
 * 能力时提示升级(对齐AF pickFolder兜底)。
 */
export function LocalFilesMessage({ className, files }: LocalFilesMessageProps) {
  const { t } = useI18n()
  if (!isDesktopClient() || files.length === 0) return null

  const openLocalFile = async (path: string) => {
    if (!window.appWeb?.openLocalFile) {
      toast.error(t('chat.localFiles.desktopOutdated'))
      return
    }
    try {
      const res = await window.appWeb.openLocalFile(path)
      if (!res?.ok) {
        toast.error(res?.error || t('chat.localFiles.openFailedCheck'))
      }
    } catch {
      toast.error(t('chat.localFiles.openFailedRetry'))
    }
  }

  return (
    <div className={cn('mt-3', className)}>
      <div className="flex items-center gap-3 flex-wrap max-w-[600px]">
        {files.map((f) => (
          <button
            key={f.path}
            type="button"
            onClick={() => void openLocalFile(f.path)}
            title={t('chat.localFiles.openTitle', { path: f.path })}
            aria-label={t('chat.localFiles.openAria', { name: f.filename })}
            className="flex items-center gap-3 rounded-lg border border-border bg-card p-3 flex-shrink-0 cursor-pointer hover:bg-accent transition-colors text-left"
            style={{ width: CARD_WIDTH, height: CARD_HEIGHT }}
          >
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-info-100 dark:bg-info-950/40 text-info-600 dark:text-info-400">
              <FileText size={18} />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-semibold text-foreground truncate">{f.filename}</p>
              <p className="text-xs text-muted-foreground mt-0.5 truncate">
                {t('chat.localFiles.cardHint')}
              </p>
            </div>
            <FolderOpen size={16} className="shrink-0 text-muted-foreground" />
          </button>
        ))}
      </div>
    </div>
  )
}
