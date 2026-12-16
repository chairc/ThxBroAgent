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
 * 附件预览类型判定(单一定义点)
 *
 * 由 FilePreviewPanel 消费: 根据扩展名解析预览渲染方式。
 * 纯函数无副作用,独立成模块便于单元测试与复用。
 */

export type PreviewKind =
  | 'text' // 文本类: 直接读取内容渲染
  | 'markdown' // Markdown: 读取内容后按 markdown 渲染(非源码)
  | 'html' // HTML: iframe sandbox 渲染网页效果(非源码)
  | 'image' // 图片类: img 直链渲染
  | 'pdf' // PDF: 桌面端iframe内嵌, 移动端pdf.js画布渲染
  | 'docx' // Word文档: docx-preview 渲染
  | 'xlsx' // Excel表格: SheetJS 解析渲染
  | 'pptx' // PPT演示文稿: pptx-preview 渲染
  | 'unsupported' // 不支持预览: 引导下载

const TEXT_EXTENSIONS = new Set([
  'txt', 'json', 'xml', 'css', 'scss', 'sass', 'less',
  'js', 'jsx', 'ts', 'tsx', 'vue', 'py', 'java', 'go', 'rs', 'c', 'cpp', 'h', 'hpp',
  'cs', 'php', 'rb', 'swift', 'kt', 'scala', 'sh', 'bash', 'zsh', 'yml', 'yaml',
  'toml', 'ini', 'conf', 'config', 'log', 'csv', 'sql', 'r', 'dart', 'lua', 'perl',
])

/** Markdown 类: 渲染为富文本而非源码(与普通文本区分) */
const MARKDOWN_EXTENSIONS = new Set(['md', 'markdown'])

/** HTML 类: iframe 渲染网页效果而非源码(交付物html为自包含报告,含内联图表脚本) */
const HTML_EXTENSIONS = new Set(['html', 'htm'])

const IMAGE_EXTENSIONS = new Set([
  'jpg', 'jpeg', 'png', 'gif', 'svg', 'webp', 'bmp', 'ico',
])

const PDF_EXTENSIONS = new Set(['pdf'])

/** 仅docx(OOXML)可前端渲染;.doc为老二进制格式,docx-preview不支持,归unsupported */
const DOCX_EXTENSIONS = new Set(['docx'])

const XLSX_EXTENSIONS = new Set(['xlsx', 'xls'])

/** 仅pptx(OOXML)可前端渲染;.ppt为老二进制格式,pptx-preview不支持,归unsupported */
const PPTX_EXTENSIONS = new Set(['pptx'])

/**
 * 解析扩展名对应的预览渲染方式
 *
 * @param extension 扩展名(兼容带点形态如".docx"与裸形态"docx",大小写不敏感)
 */
export function resolvePreviewKind(extension: string): PreviewKind {
  const ext = extension.toLowerCase().replace(/^\./, '')
  if (MARKDOWN_EXTENSIONS.has(ext)) return 'markdown'
  if (HTML_EXTENSIONS.has(ext)) return 'html'
  if (TEXT_EXTENSIONS.has(ext)) return 'text'
  if (IMAGE_EXTENSIONS.has(ext)) return 'image'
  if (PDF_EXTENSIONS.has(ext)) return 'pdf'
  if (DOCX_EXTENSIONS.has(ext)) return 'docx'
  if (XLSX_EXTENSIONS.has(ext)) return 'xlsx'
  if (PPTX_EXTENSIONS.has(ext)) return 'pptx'
  return 'unsupported'
}

/**
 * 大附件预览防护阈值(防浏览器卡死)
 *
 * 全量DOM渲染是主线程卡死根因(大日志文本/几十万单元格表格/长文档),
 * 图片由浏览器原生渲染、移动端PDF经pdf.js逐页画布渲染, 均不会一次性铺满DOM。
 */
export const PREVIEW_LIMITS = {
  /** 文本预览最多读取字节(512KB,超出截断并提示下载查看全文) */
  TEXT_MAX_BYTES: 512 * 1024,
  /** 表格单工作表最多渲染行数(超出截断并提示总行数) */
  XLSX_MAX_RENDER_ROWS: 200,
  /** xlsx超过该字节数不做前端解析(引导下载) */
  XLSX_MAX_FILE_BYTES: 50 * 1024 * 1024,
  /** docx超过该字节数不做前端渲染(引导下载) */
  DOCX_MAX_FILE_BYTES: 50 * 1024 * 1024,
  /** docx超过该字节数仍渲染但提示可能较慢 */
  DOCX_SLOW_HINT_BYTES: 20 * 1024 * 1024,
  /** pptx超过该字节数不做前端渲染(引导下载) */
  PPTX_MAX_FILE_BYTES: 50 * 1024 * 1024,
  /** pptx超过该字节数仍渲染但提示可能较慢 */
  PPTX_SLOW_HINT_BYTES: 20 * 1024 * 1024,
} as const

/** 文件是否超过对应类型的预览防护上限(超限引导下载) */
export function exceedsPreviewLimit(kind: PreviewKind, sizeBytes: number): boolean {
  if (kind === 'xlsx') return sizeBytes > PREVIEW_LIMITS.XLSX_MAX_FILE_BYTES
  if (kind === 'docx') return sizeBytes > PREVIEW_LIMITS.DOCX_MAX_FILE_BYTES
  if (kind === 'pptx') return sizeBytes > PREVIEW_LIMITS.PPTX_MAX_FILE_BYTES
  return false
}
