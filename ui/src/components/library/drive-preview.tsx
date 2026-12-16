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
import {
  Download,
  MessageSquarePlus,
  Pencil,
  Share2,
  Star,
  StarOff,
  UserRoundCog,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { driveApi } from '@/lib/api/drive'
import type { DriveContentData, DriveEntry } from '@/lib/api/types'
import { cn, formatFileSize } from '@/lib/utils'

const IMAGE_EXTENSIONS = new Set(['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'bmp'])

/**
 * 文件预览
 *
 * 文本类直接渲染；图片/PDF 使用预签名地址；Office 文件展示后端抽取文本。
 */
export function DrivePreview({
  entry,
  content,
  loading,
  favorite,
  onEdit,
  onDownload,
  onAddToChat,
  onShare,
  onAgent,
  onToggleFavorite,
  canWrite = true,
  className,
}: Readonly<{
  entry: DriveEntry
  content: DriveContentData | null
  loading: boolean
  favorite: boolean
  onEdit: () => void
  onDownload: () => void
  onAddToChat: () => void
  onShare: () => void
  onAgent: () => void
  onToggleFavorite: () => void
  /** 无文件库写码时隐藏写入口(收藏/共享/编辑/Agent 授权) */
  canWrite?: boolean
  className?: string
}>) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [mediaUrl, setMediaUrl] = useState<string>('')
  const extension = entry.extension.toLowerCase()
  const isImage = IMAGE_EXTENSIONS.has(extension)
  const isPdf = extension === 'pdf'
  const isText = entry.content_kind !== 'binary'

  useEffect(() => {
    let alive = true
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 切换文件时重置预览地址
    setMediaUrl('')
    if (!isImage && !isPdf) return
    driveApi
      .getDownloadUrl(entry.entry_id)
      .then((url) => {
        if (alive) setMediaUrl(url)
      })
      .catch(() => {
        if (alive) setMediaUrl(driveApi.getProxyDownloadUrl(entry.entry_id))
      })
    return () => {
      alive = false
    }
  }, [entry.entry_id, isImage, isPdf])

  return (
    <div className={cn('flex h-full min-h-0 flex-col', className)}>
      <div className="flex items-center justify-between gap-2 border-b px-3 py-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium" title={entry.name}>
            {entry.name}
          </p>
          <p className="text-xs text-muted-foreground">
            {entry.entry_type === 'folder'
              ? t('library.common.folder')
              : `${entry.extension || t('library.common.file')} · ${formatFileSize(entry.size_bytes)}`}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1">
          {canWrite && (
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={onToggleFavorite}
              aria-label={
                favorite ? t('library.actions.unfavorite') : t('library.actions.favorite')
              }
            >
              {favorite ? <Star className="size-4 fill-current" /> : <StarOff className="size-4" />}
            </Button>
          )}
          {entry.entry_type === 'file' && (
            <>
              <Button variant="ghost" size="sm" onClick={onDownload}>
                <Download className="size-4" />
                {t('library.actions.download')}
              </Button>
              <Button variant="ghost" size="sm" onClick={onAddToChat}>
                <MessageSquarePlus className="size-4" />
                {t('library.actions.addToChat')}
              </Button>
              {canWrite && (
                <>
                  <Button variant="ghost" size="sm" onClick={onShare}>
                    <Share2 className="size-4" />
                    {t('library.actions.share')}
                  </Button>
                  {isText && (
                    <Button variant="ghost" size="sm" onClick={onEdit}>
                      <Pencil className="size-4" />
                      {t('library.actions.open')}
                    </Button>
                  )}
                  <Button variant="ghost" size="sm" onClick={onAgent}>
                    <UserRoundCog className="size-4" />
                    {t('library.actions.agent')}
                  </Button>
                </>
              )}
            </>
          )}
        </div>
      </div>

      <div
        key={entry.entry_id}
        className={cn(
          'min-h-0 flex-1 overflow-auto p-4',
          motionEnabled && 'motion-fade-up'
        )}
      >
        {loading && <p className="text-sm text-muted-foreground">{t('library.common.loading')}</p>}

        {!loading && isImage && mediaUrl && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={mediaUrl} alt={entry.name} className="mx-auto max-h-full max-w-full rounded-md" />
        )}
        {!loading && isPdf && mediaUrl && (
          <iframe title={entry.name} src={mediaUrl} className="h-[70vh] w-full rounded-md border" />
        )}
        {!loading && !isImage && !isPdf && entry.content_kind === 'markdown' && content && (
          <MarkdownContent content={content.text_content} />
        )}
        {!loading && !isImage && !isPdf && entry.content_kind === 'html' && content && (
          <iframe
            title={entry.name}
            className="h-[70vh] w-full rounded-md border bg-white"
            sandbox=""
            srcDoc={content.text_content}
          />
        )}
        {!loading && !isImage && !isPdf && entry.content_kind === 'text' && content && (
          <pre className="whitespace-pre-wrap break-words text-sm">{content.text_content}</pre>
        )}
        {!loading && !isImage && !isPdf && entry.content_kind === 'binary' && (
          <div className="space-y-3">
            {content?.text_content ? (
              <>
                <p className="text-xs font-medium text-muted-foreground">
                  {t('library.preview.extractedText')}
                </p>
                <pre className="whitespace-pre-wrap break-words text-sm">
                  {content.text_content}
                </pre>
              </>
            ) : (
              <p className="text-sm text-muted-foreground">{t('library.preview.noPreview')}</p>
            )}
            <Button variant="outline" size="sm" onClick={onDownload}>
              <Download className="size-4" />
              {t('library.preview.download')}
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}
