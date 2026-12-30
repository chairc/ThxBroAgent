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

/**
 * 文件预览内容加载器(按预览类型获取可渲染数据)
 *
 * 由 FilePreviewPanel 消费: 把按类型分支的异步加载从组件回调中拆为具名函数,
 * 便于单测覆盖请求顺序与切换文件后的过期结果丢弃。
 */

import { PREVIEW_LIMITS, type PreviewKind } from '@/lib/files/file-preview'

/** xlsx工作表预览数据(行数截断防大表DOM爆炸) */
export type SheetPreviewData = {
  name: string
  rows: string[][]
  totalRows: number
  truncated: boolean
}

/** 异步预览加载结果(由调用方按 type 写入对应组件状态) */
export type PreviewLoadOutcome =
  | { type: 'url'; url: string }
  | { type: 'pdfBytes'; data: ArrayBuffer }
  | { type: 'text'; content: string; truncated: boolean }
  | { type: 'sheets'; sheets: SheetPreviewData[] }

/** 需要异步取数据的预览类型(docx/pptx 只提示慢文档, 由组件直接处理) */
export type AsyncPreviewKind = Exclude<PreviewKind, 'unsupported' | 'docx' | 'pptx'>

/** 加载上下文: 依赖组件注入, 便于单测替换文件接口与当前请求判定 */
export type PreviewLoadContext = {
  fileId: string
  isCurrent: () => boolean
  isMobile: boolean
  resolveUrl: (fileId: string) => Promise<string>
  buildTypedBlobUrl: (fileId: string, mimeType: string) => Promise<string>
  downloadFile: (fileId: string) => Promise<Blob>
  parseXlsx: (fileId: string) => Promise<SheetPreviewData[]>
}

/** 预览状态写入器(由组件 setState 提供) */
export type PreviewStateSetters = {
  setPreviewUrl: (url: string | null) => void
  setPdfData: (data: ArrayBuffer | null) => void
  setContent: (content: string | null) => void
  setTextTruncated: (truncated: boolean) => void
  setSheets: (sheets: SheetPreviewData[]) => void
  setActiveSheet: (index: number) => void
}

/** 加载图片预览: 优先OSS直链, 直链不可用时由 resolveUrl 回退代理Blob */
async function loadImagePreview(context: PreviewLoadContext): Promise<PreviewLoadOutcome | null> {
  const url = await context.resolveUrl(context.fileId)
  if (!context.isCurrent()) {
    URL.revokeObjectURL(url)
    return null
  }
  return { type: 'url', url }
}

/**
 * 加载PDF预览数据
 *
 * 移动端浏览器不支持iframe内嵌PDF, 改为下载原始字节交由 PdfPreview 画布渲染;
 * 桌面网页端以带MIME的blob URL交给iframe内嵌。
 */
async function loadPdfPreview(context: PreviewLoadContext): Promise<PreviewLoadOutcome | null> {
  if (context.isMobile) {
    const blob = await context.downloadFile(context.fileId)
    const data = await blob.arrayBuffer()
    if (!context.isCurrent()) return null
    return { type: 'pdfBytes', data }
  }
  const url = await context.buildTypedBlobUrl(context.fileId, 'application/pdf')
  if (!context.isCurrent()) {
    URL.revokeObjectURL(url)
    return null
  }
  return { type: 'url', url }
}

/** 加载HTML预览URL: 以字节重建blob并声明text/html, 绕开直链disposition下载头与octet-stream MIME */
async function loadHtmlPreview(context: PreviewLoadContext): Promise<PreviewLoadOutcome | null> {
  const url = await context.buildTypedBlobUrl(context.fileId, 'text/html; charset=utf-8')
  if (!context.isCurrent()) {
    URL.revokeObjectURL(url)
    return null
  }
  return { type: 'url', url }
}

/** 加载文本/Markdown预览内容: 大文件只读前512KB(防 blob.text() 全量解码卡死主线程) */
async function loadTextPreview(context: PreviewLoadContext): Promise<PreviewLoadOutcome | null> {
  const blob = await context.downloadFile(context.fileId)
  const oversized = blob.size > PREVIEW_LIMITS.TEXT_MAX_BYTES
  const slice = oversized ? blob.slice(0, PREVIEW_LIMITS.TEXT_MAX_BYTES) : blob
  const content = await slice.text()
  if (!context.isCurrent()) return null
  return { type: 'text', content, truncated: oversized }
}

/** 加载xlsx工作表预览数据: 空工作簿由 parseXlsx 抛错 */
async function loadXlsxPreview(context: PreviewLoadContext): Promise<PreviewLoadOutcome | null> {
  const sheets = await context.parseXlsx(context.fileId)
  if (!context.isCurrent()) return null
  return { type: 'sheets', sheets }
}

/** 预览类型到加载函数的映射(text与markdown共用同一读取链路) */
const PREVIEW_LOADERS: Record<
  AsyncPreviewKind,
  (context: PreviewLoadContext) => Promise<PreviewLoadOutcome | null>
> = {
  image: loadImagePreview,
  pdf: loadPdfPreview,
  html: loadHtmlPreview,
  text: loadTextPreview,
  markdown: loadTextPreview,
  xlsx: loadXlsxPreview,
}

/**
 * 按异步预览类型加载数据
 *
 * @param type 预览类型(docx/pptx/unsupported 不在此处理)
 * @param context 加载上下文
 * @returns 加载结果; 文件已切换时返回 null
 */
export function loadPreviewOutcome(
  type: AsyncPreviewKind,
  context: PreviewLoadContext,
): Promise<PreviewLoadOutcome | null> {
  return PREVIEW_LOADERS[type](context)
}

/**
 * 把加载结果写入预览状态
 *
 * @param outcome 加载结果
 * @param setters 组件状态写入器
 */
export function applyPreviewOutcome(
  outcome: PreviewLoadOutcome,
  setters: PreviewStateSetters,
): void {
  if (outcome.type === 'url') {
    setters.setPreviewUrl(outcome.url)
  } else if (outcome.type === 'pdfBytes') {
    setters.setPdfData(outcome.data)
  } else if (outcome.type === 'text') {
    setters.setContent(outcome.content)
    setters.setTextTruncated(outcome.truncated)
  } else {
    setters.setSheets(outcome.sheets)
    setters.setActiveSheet(0)
  }
}
