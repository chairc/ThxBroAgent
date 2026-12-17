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

import { useRef, useState, useCallback } from 'react'
import { Upload, FileText, X, Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useI18n } from '@/i18n/provider'

/** 二进制文件大小上限(对齐服务端 binary_extractors.MAX_RAW_BYTES) */
const MAX_BINARY_BYTES = 10 * 1024 * 1024

/**
 * 文本类文件扩展名白名单
 */
export const TEXT_EXTENSION_GROUPS: Record<string, string[]> = {
  文档: ['.md', '.markdown', '.txt', '.rst', '.log', '.csv', '.tsv'],
  数据: ['.json', '.xml', '.yaml', '.yml', '.toml', '.ini', '.conf', '.properties', '.env'],
  代码: [
    '.py', '.js', '.ts', '.tsx', '.jsx', '.java', '.c', '.h', '.cpp', '.go',
    '.rs', '.rb', '.php', '.sh', '.bat', '.ps1', '.sql', '.html', '.htm', '.css',
  ],
}

export const BINARY_EXTENSIONS = ['.pdf', '.docx', '.xlsx', '.pptx']

const TEXT_EXTENSIONS = Object.values(TEXT_EXTENSION_GROUPS).flat()
const ALL_EXTENSIONS = [...TEXT_EXTENSIONS, ...BINARY_EXTENSIONS]

/** 待上传文件项 */
interface FileItem {
  id: string
  filename: string
  content: string
  encoding: 'text' | 'base64'
  size: number
  /** 上传状态 */
  status: 'pending' | 'uploading' | 'success' | 'error'
  error?: string
}

type DocumentImportPanelProps = Readonly<{
  kbName: string
  onSubmit: (filename: string, content: string, encoding: 'text' | 'base64') => Promise<boolean>
  /** 关闭导入面板(取消或全部导入完成) */
  onClose: () => void
}>

/**
 * 文档批量导入面板(右侧内嵌, 非弹窗)
 *
 * 支持:
 * - 拖拽/选择多文件批量上传
 * - 文件列表展示(状态/大小/名称)
 * - 逐文件提交(一个失败不影响其他)
 */
export function DocumentImportPanel({
  kbName,
  onSubmit,
  onClose,
}: DocumentImportPanelProps) {
  const { t } = useI18n()
  const [files, setFiles] = useState<FileItem[]>([])
  const [dragOver, setDragOver] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  /** ArrayBuffer→base64 */
  const arrayBufferToBase64 = (buffer: ArrayBuffer): string => {
    const bytes = new Uint8Array(buffer)
    const CHUNK = 0x8000
    let binary = ''
    for (let i = 0; i < bytes.length; i += CHUNK) {
      binary += String.fromCharCode(...bytes.subarray(i, i + CHUNK))
    }
    return btoa(binary)
  }

  /** 读取文件并添加到列表 */
  const addFiles = useCallback(async (fileList: FileList | File[]) => {
    const newFiles: FileItem[] = []
    const array = Array.from(fileList)

    for (const file of array) {
      const lower = file.name.toLowerCase()
      const isText = TEXT_EXTENSIONS.some((ext) => lower.endsWith(ext))
      const isBinary = BINARY_EXTENSIONS.some((ext) => lower.endsWith(ext))

      if (!isText && !isBinary) {
        newFiles.push({
          id: `${file.name}-${Date.now()}-${Math.random()}`,
          filename: file.name,
          content: '',
          encoding: 'text',
          size: file.size,
          status: 'error',
          error: t('knowledge.import.unsupported'),
        })
        continue
      }

      if (isBinary && file.size > MAX_BINARY_BYTES) {
        newFiles.push({
          id: `${file.name}-${Date.now()}-${Math.random()}`,
          filename: file.name,
          content: '',
          encoding: 'base64',
          size: file.size,
          status: 'error',
          error: t('knowledge.import.tooLarge', {
            limit: Math.floor(MAX_BINARY_BYTES / 1024 / 1024),
          }),
        })
        continue
      }

      try {
        if (isBinary) {
          const base64 = arrayBufferToBase64(await file.arrayBuffer())
          newFiles.push({
            id: `${file.name}-${Date.now()}-${Math.random()}`,
            filename: file.name,
            content: base64,
            encoding: 'base64',
            size: file.size,
            status: 'pending',
          })
        } else {
          const text = await file.text()
          newFiles.push({
            id: `${file.name}-${Date.now()}-${Math.random()}`,
            filename: file.name,
            content: text,
            encoding: 'text',
            size: file.size,
            status: 'pending',
          })
        }
      } catch {
        newFiles.push({
          id: `${file.name}-${Date.now()}-${Math.random()}`,
          filename: file.name,
          content: '',
          encoding: 'text',
          size: file.size,
          status: 'error',
          error: t('knowledge.import.readFailed'),
        })
      }
    }

    setFiles((prev) => [...prev, ...newFiles])
  }, [t])

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault()
      setDragOver(false)
      if (e.dataTransfer.files.length > 0) {
        void addFiles(e.dataTransfer.files)
      }
    },
    [addFiles],
  )

  /** 单文件提交 */
  const submitSingle = async (file: FileItem): Promise<FileItem> => {
    const updated = { ...file, status: 'uploading' as const }
    setFiles((prev) => prev.map((f) => (f.id === file.id ? updated : f)))
    try {
      const success = await onSubmit(file.filename, file.content, file.encoding)
      return {
        ...file,
        status: success ? ('success' as const) : ('error' as const),
        error: success ? undefined : t('knowledge.import.failed'),
      }
    } catch (e) {
      return {
        ...file,
        status: 'error' as const,
        error: e instanceof Error ? e.message : t('knowledge.import.failed'),
      }
    }
  }

  /** 批量提交所有待处理文件 */
  const handleSubmitAll = async () => {
    const pending = files.filter((f) => f.status === 'pending')
    if (pending.length === 0) return

    setSubmitting(true)
    const results = await Promise.all(pending.map((f) => submitSingle(f)))
    setFiles((prev) => {
      const map = new Map(results.map((r) => [r.id, r]))
      return prev.map((f) => map.get(f.id) ?? f)
    })
    setSubmitting(false)

    // 全部成功后自动收起导入面板
    if (results.every((r) => r.status === 'success')) {
      setTimeout(() => onClose(), 500)
    }
  }

  const removeFile = (id: string) => {
    setFiles((prev) => prev.filter((f) => f.id !== id))
  }

  const pendingCount = files.filter((f) => f.status === 'pending').length
  const successCount = files.filter((f) => f.status === 'success').length
  const totalValid = files.length

  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      {/* 头部 */}
      <div className="flex items-center justify-between gap-2 border-b px-3 py-2">
        <div className="min-w-0">
          <h3 className="text-sm font-medium">{t('knowledge.common.importDocuments')}</h3>
          <p className="truncate text-xs text-muted-foreground">
            {t('knowledge.import.subtitle', { name: kbName })}
            {successCount > 0 &&
              t('knowledge.import.successSuffix', { done: successCount, total: totalValid })}
          </p>
        </div>
        <Button
          size="icon-xs"
          variant="ghost"
          className="cursor-pointer"
          title={t('knowledge.import.close')}
          disabled={submitting}
          onClick={onClose}
        >
          <X />
        </Button>
      </div>

      <div className="flex flex-col gap-3 p-3">
        {/* 拖拽上传区域 */}
        <div
          onDrop={handleDrop}
          onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
          onDragLeave={() => setDragOver(false)}
          className={`flex cursor-pointer flex-col items-center justify-center gap-1.5 rounded-lg border-2 border-dashed px-3 py-5 text-sm text-muted-foreground transition-colors hover:bg-accent ${
            dragOver ? 'border-primary bg-accent' : ''
          }`}
          onClick={() => fileInputRef.current?.click()}
        >
          <Upload className={`h-7 w-7 ${dragOver ? 'text-primary' : ''}`} />
          <span>{t('knowledge.common.dropHint')}</span>
          <span className="text-xs text-muted-foreground">
            {t('knowledge.import.supportedFormats')}
          </span>
        </div>
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept={ALL_EXTENSIONS.join(',')}
          className="hidden"
          onChange={(e) => {
            if (e.target.files && e.target.files.length > 0) {
              void addFiles(e.target.files)
            }
            e.target.value = ''
          }}
        />

        {/* 文件列表 */}
        {files.length > 0 && (
          <div className="flex max-h-56 flex-col gap-1 overflow-y-auto rounded-lg border">
            {files.map((file) => (
              <div
                key={file.id}
                className={`flex items-center gap-2 border-b px-3 py-2 text-sm last:border-b-0 ${
                  file.status === 'success' ? 'bg-muted/50' : ''
                } ${file.status === 'error' ? 'bg-destructive/5' : ''}`}
              >
                <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
                <span className="min-w-0 flex-1 truncate" title={file.filename}>
                  {file.filename}
                </span>
                <span className="shrink-0 text-xs text-muted-foreground">
                  {file.size > 1024
                    ? `${(file.size / 1024).toFixed(1)} KB`
                    : `${file.size} B`}
                </span>
                {file.status === 'uploading' && (
                  <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
                )}
                {file.status === 'success' && (
                  <span className="text-xs text-success-600">✓</span>
                )}
                {file.status === 'error' && (
                  <span className="max-w-[120px] truncate text-xs text-destructive" title={file.error}>
                    {file.error}
                  </span>
                )}
                {file.status !== 'uploading' && (
                  <button
                    type="button"
                    className="cursor-pointer text-muted-foreground hover:text-destructive"
                    onClick={() => removeFile(file.id)}
                  >
                    <X className="h-3 w-3" />
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="flex justify-end gap-2 border-t px-3 py-2">
        <Button
          size="sm"
          variant="outline"
          className="cursor-pointer"
          onClick={onClose}
          disabled={submitting}
        >
          {t('common.cancel')}
        </Button>
        <Button
          size="sm"
          className="cursor-pointer"
          onClick={() => void handleSubmitAll()}
          disabled={submitting || pendingCount === 0}
        >
          {submitting ? (
            <>
              <Loader2 className="mr-1 h-4 w-4 animate-spin" />
              {t('knowledge.import.submitting')}
            </>
          ) : (
            t('knowledge.import.submit', { count: pendingCount })
          )}
        </Button>
      </div>
    </div>
  )
}
