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

import { useEffect, useMemo, useState } from 'react'
import CodeMirror from '@uiw/react-codemirror'
import { markdown } from '@codemirror/lang-markdown'
import { html } from '@codemirror/lang-html'
import { useTheme } from 'next-themes'
import { Eye, Pencil, Save, X } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { driveApi } from '@/lib/api/drive'
import { ApiError } from '@/lib/api/fetch'
import { cn } from '@/lib/utils'
import type { DriveEntry } from '@/lib/api/types'

/**
 * 文件库文本编辑器
 *
 * Markdown/HTML/TXT 使用 CodeMirror；Markdown 复用项目渲染器预览，
 * HTML 预览使用 sandbox iframe 隔离脚本。
 */
export function DriveEditor({
  entry,
  initialContent,
  initialUpdatedAt,
  onSaved,
  onClose,
}: Readonly<{
  entry: DriveEntry
  initialContent: string
  initialUpdatedAt: string
  onSaved: (entry: DriveEntry) => void
  onClose: () => void
}>) {
  const { t } = useI18n()
  const { resolvedTheme } = useTheme()
  const { enabled: motionEnabled } = useMotion()
  const [content, setContent] = useState(initialContent)
  const [baseUpdatedAt, setBaseUpdatedAt] = useState(initialUpdatedAt)
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [preview, setPreview] = useState(false)

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 切换文件时同步回填正文与乐观锁版本
    setContent(initialContent)
    setBaseUpdatedAt(initialUpdatedAt)
    setDirty(false)
  }, [entry.entry_id, initialContent, initialUpdatedAt])

  const extensions = useMemo(() => {
    if (entry.content_kind === 'markdown') return [markdown()]
    if (entry.content_kind === 'html') return [html()]
    return []
  }, [entry.content_kind])

  const handleSave = async () => {
    setSaving(true)
    try {
      const updated = await driveApi.saveContent(entry.entry_id, {
        content,
        base_updated_at: baseUpdatedAt,
      })
      setBaseUpdatedAt(updated.updated_at)
      setDirty(false)
      onSaved(updated)
      toast.success(t('library.toast.saved'))
    } catch (error) {
      if (error instanceof ApiError && error.code === 409) {
        toast.error(t('library.editor.conflict'))
      } else {
        toast.error(
          t('library.toast.error', {
            detail: error instanceof Error ? error.message : String(error),
          })
        )
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between gap-2 border-b px-3 py-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium">{entry.name}</p>
          <p className="text-xs text-muted-foreground">
            {dirty ? t('library.editor.unsaved') : t('library.editor.saved')}
          </p>
        </div>
        <div className="flex items-center gap-1">
          {entry.content_kind !== 'text' && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setPreview((value) => !value)}
              aria-label={t('library.editor.preview')}
            >
              {preview ? <Pencil className="size-4" /> : <Eye className="size-4" />}
              {t('library.editor.preview')}
            </Button>
          )}
          <Button size="sm" onClick={() => void handleSave()} disabled={saving || !dirty}>
            <Save className="size-4" />
            {t('library.editor.save')}
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={onClose}
            aria-label={t('library.common.close')}
          >
            <X className="size-4" />
          </Button>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-auto">
        {preview && entry.content_kind === 'markdown' && (
          <div className={cn('p-4', motionEnabled && 'motion-fade-up')}>
            <MarkdownContent content={content} />
          </div>
        )}
        {preview && entry.content_kind === 'html' && (
          <iframe
            title={entry.name}
            className={cn(
              'h-full min-h-96 w-full border-0 bg-white',
              motionEnabled && 'motion-fade-up'
            )}
            sandbox=""
            srcDoc={content}
          />
        )}
        {!preview && (
          <CodeMirror
            value={content}
            className="h-full"
            height="100%"
            minHeight="360px"
            theme={resolvedTheme === 'dark' ? 'dark' : 'light'}
            extensions={extensions}
            placeholder={t('library.editor.placeholder')}
            onChange={(value) => {
              setContent(value)
              setDirty(true)
            }}
          />
        )}
      </div>
    </div>
  )
}
