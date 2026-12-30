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

/**
 * 文件库预览内容: 解析预览形态并按类型渲染对应视图
 *
 * 由 DrivePreview 消费: 集中处理加载中与图片、PDF、Markdown、HTML、文本、二进制分支,
 * 主组件只负责工具栏、请求与状态。
 */

import { Download } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import type { DriveContentData, DriveContentKind } from '@/lib/api/types'
import type { MessageKey, MessageParams } from '@/i18n/types'

/** 翻译函数签名(与 useI18n 的 t 一致) */
type Translate = (key: MessageKey, params?: MessageParams) => string

const IMAGE_EXTENSIONS = new Set(['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'bmp'])

/** 预览形态: 图片与 PDF 优先按扩展名判定, 其余沿用正文类型 */
export type DrivePreviewKind = 'image' | 'pdf' | DriveContentKind

/** 预览内容区域属性 */
export type DrivePreviewContentProps = Readonly<{
  /** 预览形态 */
  kind: DrivePreviewKind
  /** 是否正在加载正文 */
  loading: boolean
  /** 文件名, 用作图片替代文本与 iframe 标题 */
  entryName: string
  /** 图片/PDF 预签名或代理地址, 未就绪时为空串 */
  mediaUrl: string
  /** 文本型正文, 未加载或无需正文时为 null */
  content: DriveContentData | null
  /** 二进制文件无抽取文本时的下载动作 */
  onDownload: () => void
  /** 翻译函数 */
  t: Translate
}>

/**
 * 按扩展名与正文类型解析预览形态
 *
 * Args:
 *   extension: 文件扩展名(不区分大小写)
 *   contentKind: 后端标注的正文类型
 *
 * Returns:
 *   预览形态; 图片/PDF 按扩展名判定, 其余与正文类型一致
 */
export function resolveDrivePreviewKind(
  extension: string,
  contentKind: DriveContentKind
): DrivePreviewKind {
  const ext = extension.toLowerCase()
  if (IMAGE_EXTENSIONS.has(ext)) return 'image'
  if (ext === 'pdf') return 'pdf'
  return contentKind
}

/** 二进制文件视图: 展示后端抽取文本, 无抽取内容时提示暂无预览并提供下载 */
function BinaryPreview({
  content,
  onDownload,
  t,
}: {
  content: DriveContentData | null
  onDownload: () => void
  t: Translate
}) {
  return (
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
  )
}

/**
 * 文件库预览内容区域
 *
 * 加载中只展示加载文案; 其余按预览形态渲染, 正文未就绪时对应分支不渲染。
 */
export function DrivePreviewContent({
  kind,
  loading,
  entryName,
  mediaUrl,
  content,
  onDownload,
  t,
}: DrivePreviewContentProps) {
  if (loading) {
    return <p className="text-sm text-muted-foreground">{t('library.common.loading')}</p>
  }

  switch (kind) {
    case 'image':
      return mediaUrl ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={mediaUrl} alt={entryName} className="mx-auto max-h-full max-w-full rounded-md" />
      ) : null
    case 'pdf':
      return mediaUrl ? (
        <iframe title={entryName} src={mediaUrl} className="h-[70vh] w-full rounded-md border" />
      ) : null
    case 'markdown':
      return content ? <MarkdownContent content={content.text_content} /> : null
    case 'html':
      return content ? (
        <iframe
          title={entryName}
          className="h-[70vh] w-full rounded-md border bg-white"
          sandbox=""
          srcDoc={content.text_content}
        />
      ) : null
    case 'text':
      return content ? (
        <pre className="whitespace-pre-wrap break-words text-sm">{content.text_content}</pre>
      ) : null
    case 'binary':
      return <BinaryPreview content={content} onDownload={onDownload} t={t} />
    default:
      return null
  }
}
