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

import {useState, useRef, useEffect, useCallback, type ReactNode} from 'react'
import {cn, formatFileSize} from '@/lib/utils'
import {ScrollArea, ScrollBar} from '@/components/ui/scroll-area'
import {Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle} from '@/components/ui/item'
import {Avatar, AvatarGroupCount} from '@/components/ui/avatar'
import {Button} from '@/components/ui/button'
import {FileText, Paperclip, XCircle, Loader2} from 'lucide-react'
import {fileApi} from '@/lib/api/file'
import type {FileInfo} from '@/lib/api/types'
import {toast} from 'sonner'
import {useI18n} from '@/i18n/provider'

export type AttachmentUploaderProps = Readonly<{
  /** 当前附件ID列表(受控) */
  value: string[]
  /** 附件变更回调 */
  onChange: (ids: string[]) => void
  /** 关联会话ID(可选, 上传时关联到该会话) */
  sessionId?: string | null
  /** 是否禁用上传和删除操作 */
  disabled?: boolean
  /** 嵌入内容(如textarea), 渲染在文件列表与按钮之间, 参考 chat-input.tsx 布局 */
  children?: ReactNode
  /** 容器额外样式 */
  className?: string
}>

/** 单文件大小上限(500MB, 与后端文件模块限制对齐) */
const MAX_FILE_SIZE = 500 * 1024 * 1024

/**
 * 附件上传组件(共享)
 *
 * 参考 chat-input.tsx 的视觉风格:
 * - 整体为圆角边框容器, 内含文件列表(顶部) + children(中部) + 上传按钮(底部)
 * - 上传按钮: 圆形 Paperclip 图标, 上传中显示 Loader2 旋转
 * - 文件列表: 横向滚动, 每个文件用 Item 卡片展示(图标+文件名+大小+删除按钮)
 * - 支持拖拽上传: 拖拽文件到容器任意位置即可上传
 *
 * 数据流:
 * - value/onChange: 受控模式, 父组件持有 string[] (文件ID列表)
 * - 内部维护 Map<id, FileInfo> 用于展示文件元数据(文件名/大小/扩展名)
 * - 新上传的文件直接获得完整 FileInfo; 已有ID异步拉取元数据
 */
export function AttachmentUploader({
  value,
  onChange,
  sessionId,
  disabled = false,
  children,
  className,
}: AttachmentUploaderProps) {
  const { t, locale } = useI18n()
  /** 文件元数据缓存(id → FileInfo) */
  const [fileInfoMap, setFileInfoMap] = useState<Map<string, FileInfo>>(new Map())
  const [uploading, setUploading] = useState(false)
  const [isDragging, setIsDragging] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // 为 value 中缺少元数据的ID异步拉取 FileInfo
  useEffect(() => {
    const missingIds = value.filter((id) => !fileInfoMap.has(id))
    if (missingIds.length === 0) return

    let cancelled = false
    missingIds.forEach(async (id) => {
      try {
        const info = await fileApi.getFileInfo(id)
        if (!cancelled) {
          setFileInfoMap((prev) => new Map(prev).set(id, info))
        }
      } catch {
        // 拉取失败时使用占位元数据, 保证列表仍能渲染
        if (!cancelled) {
          setFileInfoMap((prev) =>
            new Map(prev).set(id, {
              id,
              filename: t('automation.uploader.attachmentFallback', { id: id.slice(0, 8) }),
              filepath: '',
              key: '',
              extension: '?',
              content_type: '',
              size: 0,
            }),
          )
        }
      }
    })

    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value, t])

  /** 核心上传逻辑: 接收 File 数组, 校验并上传, 成功后通知父组件 */
  const uploadFiles = useCallback(
    async (files: File[]) => {
      if (files.length === 0) return

      // 客户端文件大小校验(超限文件直接拦截, 避免无效上传)
      const oversizedFiles = files.filter((f) => f.size > MAX_FILE_SIZE)
      if (oversizedFiles.length > 0) {
        const names = oversizedFiles
          .map((f) => (locale === 'zh-CN' ? `「${f.name}」` : `"${f.name}"`))
          .join(locale === 'zh-CN' ? '、' : ', ')
        toast.error(t('automation.uploader.oversize', { names }))
        return
      }

      setUploading(true)
      try {
        const uploadPromises = files.map(async (file) => {
          try {
            const fileInfo = await fileApi.uploadFile({
              file,
              ...(sessionId ? {session_id: sessionId} : {}),
            })
            return fileInfo
          } catch (error) {
            const errorMessage = error instanceof Error ? error.message : t('automation.uploader.uploadFailed')
            toast.error(t('automation.uploader.fileUploadFailed', { name: file.name, error: errorMessage }))
            return null
          }
        })

        const uploadedFiles = (await Promise.all(uploadPromises)).filter(
          (f): f is FileInfo => f !== null,
        )

        if (uploadedFiles.length > 0) {
          // 更新元数据缓存
          setFileInfoMap((prev) => {
            const next = new Map(prev)
            uploadedFiles.forEach((f) => next.set(f.id, f))
            return next
          })
          // 通知父组件
          onChange([...value, ...uploadedFiles.map((f) => f.id)])
          toast.success(t('automation.uploader.uploadSuccess', { count: uploadedFiles.length }))
        }
      } catch {
        toast.error(t('automation.uploader.uploadError'))
      } finally {
        setUploading(false)
      }
    },
    [value, onChange, sessionId, t, locale],
  )

  /** 文件选择按钮触发 */
  const handleFileSelect = useCallback(
    async (e: React.ChangeEvent<HTMLInputElement>) => {
      const files = e.target.files
      if (!files?.length) return
      await uploadFiles(Array.from(files))
      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
    },
    [uploadFiles],
  )

  /** 拖拽上传: dragover 阻止默认行为并标记拖拽态 */
  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    if (!isDragging) setIsDragging(true)
  }, [isDragging])

  /** 拖拽上传: dragleave 取消拖拽态 */
  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)
  }, [])

  /** 拖拽上传: drop 处理文件释放 */
  const handleDrop = useCallback(
    async (e: React.DragEvent) => {
      e.preventDefault()
      e.stopPropagation()
      setIsDragging(false)
      if (disabled || uploading) return
      const files = e.dataTransfer.files
      if (files?.length) {
        await uploadFiles(Array.from(files))
      }
    },
    [uploadFiles, disabled, uploading],
  )

  const handleRemove = useCallback(
    (fileId: string) => {
      setFileInfoMap((prev) => {
        const next = new Map(prev)
        next.delete(fileId)
        return next
      })
      onChange(value.filter((id) => id !== fileId))
    },
    [value, onChange],
  )

  const handleUploadClick = () => {
    fileInputRef.current?.click()
  }

  return (
    <div
      className={cn(
        'flex flex-col bg-card w-full rounded-2xl py-3 border transition-colors',
        isDragging && 'border-border ring-2 ring-ring/50',
        className,
      )}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      {/* 隐藏的文件输入 */}
      <input
        ref={fileInputRef}
        type="file"
        multiple
        className="hidden"
        onChange={handleFileSelect}
        disabled={uploading || disabled}
      />

      {/* 文件列表(横向滚动, 顶部展示, 参考 chat-input.tsx 样式) */}
      {value.length > 0 && (
        <div className="w-full px-4 mb-1">
          <ScrollArea className="w-full whitespace-nowrap">
            <div className="flex w-max space-x-4 pb-2">
              {value.map((id) => {
                const info = fileInfoMap.get(id)
                return (
                  <Item
                    key={id}
                    variant="muted"
                    className="p-2 flex-shrink-0 gap-2"
                  >
                    {/* 左侧文件图标 */}
                    <ItemMedia>
                      <Avatar className="size-8">
                        <AvatarGroupCount>
                          <FileText/>
                        </AvatarGroupCount>
                      </Avatar>
                    </ItemMedia>
                    {/* 文件信息 */}
                    <ItemContent className="gap-0 min-w-[120px] max-w-[200px]">
                      <ItemTitle className="text-sm text-foreground truncate">
                        {info?.filename ?? t('common.loading')}
                      </ItemTitle>
                      <ItemDescription className="text-xs">
                        {info
                          ? `${info.extension || '?'} · ${info.size > 0 ? formatFileSize(info.size) : t('automation.uploader.unknownSize')}`
                          : '...'}
                      </ItemDescription>
                    </ItemContent>
                    {/* 删除按钮 */}
                    <ItemActions>
                      <Button
                        variant="ghost"
                        size="icon-xs"
                        className="cursor-pointer"
                        onClick={() => handleRemove(id)}
                        disabled={uploading || disabled}
                      >
                        <XCircle/>
                      </Button>
                    </ItemActions>
                  </Item>
                )
              })}
            </div>
            <ScrollBar orientation="horizontal"/>
          </ScrollArea>
        </div>
      )}

      {/* 嵌入内容(如 textarea, 渲染在文件列表与按钮之间) */}
      {children && (
        <div className="px-4 mb-3">{children}</div>
      )}

      {/* 底部上传按钮 */}
      <footer className="flex flex-row justify-between w-full px-3">
        <Button
          type="button"
          variant="outline"
          className="rounded-full w-8 h-8 cursor-pointer p-0"
          onClick={handleUploadClick}
          disabled={uploading || disabled}
        >
          {uploading ? (
            <Loader2 className="size-4 animate-spin"/>
          ) : (
            <Paperclip className="size-4"/>
          )}
        </Button>
      </footer>
    </div>
  )
}
