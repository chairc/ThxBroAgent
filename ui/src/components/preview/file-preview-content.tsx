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
 * 文件预览内容区域: 按加载状态与预览类型渲染对应视图
 *
 * 由 FilePreviewPanel 消费: 集中处理加载中/失败/不支持/各类型预览分支,
 * 保持面板组件只负责状态、请求与头部交互。
 */

import type { ReactNode, RefObject } from 'react'
import { Download, FileText } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ScrollArea, ScrollBar } from '@/components/ui/scroll-area'
import { PdfPreview } from '@/components/preview/pdf-preview'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { PREVIEW_LIMITS, type PreviewKind } from '@/lib/files/file-preview'
import type { AttachmentFile } from '@/lib/session/session-events'
import type { MessageKey, MessageParams } from '@/i18n/types'
import type { SheetPreviewData } from './file-preview-loaders'

/** 翻译函数签名(与 useI18n 的 t 一致) */
type Translate = (key: MessageKey, params?: MessageParams) => string

export type FilePreviewContentProps = Readonly<{
  /** 要预览的文件信息(已在调用方判空) */
  file: AttachmentFile
  /** 由扩展名解析出的预览类型 */
  kind: PreviewKind
  /** 是否正在加载内容 */
  loading: boolean
  /** 加载失败信息 */
  error: string | null
  /** 是否超出预览体积上限(超限引导下载) */
  blockedBySize: boolean
  /** 是否移动端(<768px), 决定PDF预览方式 */
  isMobile: boolean
  /** 图片/桌面PDF/HTML预览URL */
  previewUrl: string | null
  /** 移动端PDF原始字节 */
  pdfData: ArrayBuffer | null
  /** 文本/Markdown内容 */
  content: string | null
  /** 文本是否被截断(大文件只读前512KB) */
  textTruncated: boolean
  /** xlsx逐工作表预览数据 */
  sheets: SheetPreviewData[]
  /** 当前激活工作表下标 */
  activeSheet: number
  /** docx渲染目标容器 */
  docxContainerRef: RefObject<HTMLDivElement | null>
  /** pptx渲染目标容器 */
  pptxContainerRef: RefObject<HTMLDivElement | null>
  /** 下载动作(超限/不支持提示中的下载按钮) */
  onDownload: () => void
  /** 翻译函数 */
  t: Translate
}>

/** 单元格超长文本被列宽上限截断(见globals.css .xlsx-preview-table),超过阈值补title悬浮看全文 */
function cellTooltip(value: string): string | undefined {
  return value.length > 20 ? value : undefined
}

/**
 * xlsx工作表切换标签是否展示
 *
 * 多工作表且非加载中/非错误态才展示, 与内容区域的分支条件保持独立。
 */
export function shouldShowSheetTabs(
  kind: PreviewKind,
  sheetCount: number,
  loading: boolean,
  error: string | null,
): boolean {
  return kind === 'xlsx' && sheetCount > 1 && !loading && !error
}

/** 不支持预览/超限时的引导下载视图 */
function UnsupportedPreview({
  blockedBySize,
  onDownload,
  t,
}: {
  blockedBySize: boolean
  onDownload: () => void
  t: Translate
}) {
  return (
    <div className="flex flex-col items-center justify-center h-full px-6 gap-4">
      <div className="flex h-16 w-16 items-center justify-center rounded-full bg-muted text-muted-foreground">
        <FileText size={32} />
      </div>
      <div className="text-center">
        <p className="text-sm text-foreground font-medium">
          {blockedBySize ? t('preview.unsupported.tooLarge') : t('preview.unsupported.hint')}
        </p>
        <p className="text-xs text-muted-foreground mt-1">
          {t('preview.unsupported.downloadHint')}
        </p>
      </div>
      <Button variant="outline" size="sm" onClick={onDownload} className="gap-2">
        <Download size={16} />
        {t('preview.unsupported.downloadAction')}
      </Button>
    </div>
  )
}

/** xlsx工作表表格视图(行数按 PREVIEW_LIMITS 截断并提示总行数) */
function XlsxPreview({ sheet, t }: { sheet: SheetPreviewData; t: Translate }) {
  return (
    <ScrollArea className="h-full">
      <div className="p-4 xlsx-preview-table">
        <table>
          <thead>
            <tr>
              {(sheet.rows[0] ?? []).map((cell, i) => (
                <th key={i} title={cellTooltip(cell)}>{cell}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sheet.rows.slice(1).map((row, ri) => (
              <tr key={ri}>
                {row.map((cell, ci) => (
                  <td key={ci} title={cellTooltip(cell)}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {sheet.truncated && (
          <p className="mt-3 mb-1 text-xs text-muted-foreground">
            {t('preview.xlsx.truncated', {
              total: sheet.totalRows.toLocaleString(),
              limit: PREVIEW_LIMITS.XLSX_MAX_RENDER_ROWS,
            })}
          </p>
        )}
      </div>
      {/* 列数多时表格宽度超出面板宽度,需横向滚动条(否则右侧列被裁剪) */}
      <ScrollBar orientation="horizontal" />
    </ScrollArea>
  )
}

/** 文本/Markdown内容视图(markdown按富文本渲染, 普通文本保留等宽源码) */
function TextPreview({
  kind,
  content,
  textTruncated,
  t,
}: {
  kind: PreviewKind
  content: string
  textTruncated: boolean
  t: Translate
}) {
  return (
    <ScrollArea className="h-full">
      {kind === 'markdown' ? (
        // markdown渲染为富文本(标题/列表/表格/链接),不再以源码形态展示
        <div className="p-4">
          <MarkdownContent content={content} className="md-preview" />
        </div>
      ) : (
        <pre className="p-4 text-xs font-mono whitespace-pre-wrap break-words text-foreground">
          {content}
        </pre>
      )}
      {textTruncated && (
        <p className="px-4 pb-4 text-xs text-muted-foreground">
          {t('preview.text.truncated', {
            limit: Math.round(PREVIEW_LIMITS.TEXT_MAX_BYTES / 1024),
          })}
        </p>
      )}
      {/* markdown宽表格/长代码行常超出面板宽度,需横向滚动条(否则右侧内容被裁剪) */}
      <ScrollBar orientation="horizontal" />
    </ScrollArea>
  )
}

/** 渲染PDF预览: 移动端走pdf.js画布, 桌面网页端走浏览器内建iframe */
function renderPdfPreview({
  file,
  isMobile,
  previewUrl,
  pdfData,
}: FilePreviewContentProps): ReactNode {
  if (isMobile) {
    return pdfData ? (
      // 移动端: pdf.js画布渲染, 不依赖浏览器内建PDF插件
      <ScrollArea className="h-full">
        <div className="p-3">
          <PdfPreview data={pdfData} />
        </div>
      </ScrollArea>
    ) : null
  }
  return previewUrl ? (
    // 桌面网页端: 沿用浏览器内建PDF预览
    <iframe src={previewUrl} title={file.filename} className="w-full h-full border-0" />
  ) : null
}

/** 按预览类型渲染对应内容(加载中/加载失败由调用方提前拦截) */
function renderPreviewByKind(props: FilePreviewContentProps): ReactNode {
  const {
    file,
    kind,
    previewUrl,
    content,
    textTruncated,
    sheets,
    activeSheet,
    docxContainerRef,
    pptxContainerRef,
    t,
  } = props
  switch (kind) {
    case 'image':
      return previewUrl ? (
        <ScrollArea className="h-full">
          <div className="p-4">
            {/* eslint-disable-next-line @next/next/no-img-element -- 预览图来自本地/沙箱文件, 无法走 next/image 静态优化 */}
            <img
              src={previewUrl}
              alt={file.filename}
              className="max-w-full h-auto rounded-lg border"
            />
          </div>
        </ScrollArea>
      ) : null
    case 'pdf':
      return renderPdfPreview(props)
    case 'html':
      return previewUrl ? (
        // sandbox仅放行脚本(自包含报告的内联图表交互);opaque origin隔离,
        // 禁止same-origin/顶层导航/表单提交,杜绝agent生成内容逃逸预览沙箱
        <iframe
          src={previewUrl}
          title={file.filename}
          sandbox="allow-scripts"
          referrerPolicy="no-referrer"
          className="w-full h-full border-0 bg-white"
        />
      ) : null
    case 'docx':
      return (
        <ScrollArea className="h-full">
          {/* docx-preview渲染目标: 分页纸张样式由库内嵌,外层提供灰底衬托 */}
          <div ref={docxContainerRef} className="docx-preview-container bg-muted p-4 min-h-full" />
          {/* 纸张宽度常超出面板宽度,需横向滚动条(docx表格/宽页面不被裁剪) */}
          <ScrollBar orientation="horizontal" />
        </ScrollArea>
      )
    case 'xlsx':
      return sheets.length > 0 ? <XlsxPreview sheet={sheets[activeSheet]} t={t} /> : null
    case 'pptx':
      return (
        <ScrollArea className="h-full">
          {/* pptx-preview渲染目标: 幻灯片宽度取容器实测宽度(容器不留横向内边距,否则等比缩放后会撑出横向溢出) */}
          <div ref={pptxContainerRef} className="pptx-preview-container bg-muted py-4 min-h-full" />
          {/* 面板宽度收窄后幻灯片比容器宽,保留横向滚动条避免内容被裁剪 */}
          <ScrollBar orientation="horizontal" />
        </ScrollArea>
      )
    case 'text':
    case 'markdown':
      return content !== null ? (
        <TextPreview
          kind={kind}
          content={content}
          textTruncated={textTruncated}
          t={t}
        />
      ) : null
    default:
      return null
  }
}

/**
 * 文件预览内容区域
 *
 * 加载中与加载失败优先展示; 其余状态按 kind 渲染各类型视图。
 * blockedBySize 与 kind 预览可同时存在(超限的 docx/pptx 仍保留空容器占位),
 * 与拆分前行为一致。
 */
export function FilePreviewContent(props: FilePreviewContentProps) {
  const { kind, loading, error, blockedBySize, t } = props

  if (loading) {
    return (
      <div className="flex-1 overflow-hidden">
        <div className="flex items-center justify-center h-full">
          <p className="text-sm text-muted-foreground">{t('common.loading')}</p>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex-1 overflow-hidden">
        <div className="flex items-center justify-center h-full px-6">
          <p className="text-sm text-destructive">{error}</p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex-1 overflow-hidden">
      {(kind === 'unsupported' || blockedBySize) && (
        <UnsupportedPreview blockedBySize={blockedBySize} onDownload={props.onDownload} t={t} />
      )}
      {renderPreviewByKind(props)}
    </div>
  )
}
