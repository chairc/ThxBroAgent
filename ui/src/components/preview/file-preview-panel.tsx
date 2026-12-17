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

import { useCallback, useEffect, useRef, useState } from 'react'
import { useI18n } from '@/i18n/provider'
import { fileApi } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Download, FileText, X } from 'lucide-react'
import { ScrollArea, ScrollBar } from '@/components/ui/scroll-area'
import { PdfPreview } from '@/components/preview/pdf-preview'
import { useIsMobile } from '@/hooks/use-mobile'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { formatFileSize } from '@/lib/utils'
import { toast } from 'sonner'
import { resolvePreviewKind, exceedsPreviewLimit, PREVIEW_LIMITS, type PreviewKind } from '@/lib/files/file-preview'
import type { AttachmentFile } from '@/lib/session/session-events'
import { deferTask } from '@/lib/ui/defer'

export type FilePreviewPanelProps = Readonly<{
  /** 要预览的文件信息 */
  file: AttachmentFile | null
  /** 关闭回调 */
  onClose: () => void
}>

/** docx/xlsx/pptx 渲染库懒加载(重依赖不进首屏bundle,仅对应类型预览时加载) */
async function loadDocxRenderer() {
  return import('docx-preview')
}

async function loadXlsxParser() {
  return import('xlsx')
}

async function loadPptxRenderer() {
  return import('pptx-preview')
}

/** xlsx工作表预览数据(行数截断防大表DOM爆炸) */
interface SheetPreviewData {
  name: string
  rows: string[][]
  totalRows: number
  truncated: boolean
}

/** 单元格超长文本被列宽上限截断(见globals.css .xlsx-preview-table),超过阈值补title悬浮看全文 */
function cellTooltip(value: string): string | undefined {
  return value.length > 20 ? value : undefined
}

export function FilePreviewPanel({ file, onClose }: FilePreviewPanelProps) {
  const { t } = useI18n()
  const [content, setContent] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  /** 移动端PDF原始字节: 交由pdf.js画布渲染(移动端浏览器不支持iframe内嵌PDF) */
  const [pdfData, setPdfData] = useState<ArrayBuffer | null>(null)
  /** 移动端(<768px)与桌面网页端使用不同的PDF预览策略 */
  const isMobile = useIsMobile()
  /** 文本是否被截断(大文件只读前512KB,提示下载查看全文) */
  const [textTruncated, setTextTruncated] = useState(false)
  const [sheets, setSheets] = useState<SheetPreviewData[]>([])
  const [activeSheet, setActiveSheet] = useState(0)
  const docxContainerRef = useRef<HTMLDivElement>(null)
  const pptxContainerRef = useRef<HTMLDivElement>(null)
  /** pptx预览器实例(库内部持有echarts等资源,关闭面板或切换文件时需destroy释放) */
  const pptxPreviewerRef = useRef<{ destroy: () => void } | null>(null)
  /**
   * 已渲染目标记账(容器+文件id)。
   * 容器在文件切换间是复用的,不能用"容器有子节点/promise已发起"判断是否已渲染,
   * 必须比对文件id: 否则切换同类型文件时旧内容会被误判为已渲染而不再重渲。
   * 同时按fileId记账可避免effect重跑时用请求令牌拦住真正需要的新渲染。
   */
  const docxRenderedRef = useRef<{ container: HTMLDivElement; fileId: string } | null>(null)
  const pptxRenderedRef = useRef<{ container: HTMLDivElement; fileId: string } | null>(null)
  /** 当前预览文件id(异步渲染完成时校验,避免旧文件结果覆盖新文件) */
  const currentFileIdRef = useRef<string | null>(null)
  /** 加载请求令牌: 每次切换文件自增,旧请求返回后据此丢弃状态更新 */
  const loadTokenRef = useRef(0)

  const kind: PreviewKind = file ? resolvePreviewKind(file.extension) : 'unsupported'
  /** 大文件防护: 超限类型不做前端解析,引导下载(防主线程卡死) */
  const blockedBySize = file ? exceedsPreviewLimit(kind, file.size) : false
  const fileSize = file?.size ?? 0

  /** 优先OSS直链(img/iframe子资源加载不受CORS限制);直链不可用回退代理Blob */
  const resolveUrl = useCallback(async (fileId: string): Promise<string> => {
    try {
      return await fileApi.getDirectDownloadUrl(fileId)
    } catch {
      const blob = await fileApi.downloadFile(fileId)
      return URL.createObjectURL(blob)
    }
  }, [])

  /**
   * 以代理下载的字节重建blob URL, 并显式声明MIME
   *
   * 用于HTML这类由浏览器内嵌渲染的文档: OSS直链上两个响应头都会让浏览器
   * 下载而非渲染, 而跨域直链的响应头前端无法覆写, 只能重建blob绕开:
   * 1. 直链附带 response-content-disposition=attachment
   *    (见 cos_file_storage._append_disposition_param)
   * 2. OSS对象的 Content-Type 恒为 application/octet-stream
   *    (见 cos.upload_file 的 content_type 硬编码)
   */
  const buildTypedBlobUrl = useCallback(
    async (fileId: string, mimeType: string): Promise<string> => {
      const raw = await fileApi.downloadFile(fileId)
      const typedBlob = new Blob([await raw.arrayBuffer()], { type: mimeType })
      return URL.createObjectURL(typedBlob)
    },
    []
  )

  /** 渲染docx到容器(依赖docx-preview,由调用方确保容器已挂载) */
  const renderDocx = useCallback(async (fileId: string, container: HTMLDivElement) => {
    const blob = await fileApi.downloadFile(fileId)
    const { renderAsync } = await loadDocxRenderer()
    // 下载/加载期间已切换文件: 丢弃旧结果,避免覆盖新文件内容
    if (currentFileIdRef.current !== fileId) return
    // 切文件时容器被复用: 先清空旧纸张再渲染,避免新旧内容叠加
    container.innerHTML = ''
    await renderAsync(blob, container, undefined, {
      inWrapper: true,
      ignoreWidth: false,
      ignoreHeight: false,
    })
  }, [])

  /** 解析xlsx为逐sheet的行数据(截断渲染防大表DOM爆炸) */
  const parseXlsx = useCallback(async (fileId: string): Promise<SheetPreviewData[]> => {
    const blob = await fileApi.downloadFile(fileId)
    const XLSX = await loadXlsxParser()
    const workbook = XLSX.read(await blob.arrayBuffer(), { type: 'array' })
    const result: SheetPreviewData[] = workbook.SheetNames.map((name) => {
      const allRows = XLSX.utils.sheet_to_json<string[]>(workbook.Sheets[name], {
        header: 1,
        raw: false,
        defval: '',
      }) as unknown as string[][]
      const truncated = allRows.length > PREVIEW_LIMITS.XLSX_MAX_RENDER_ROWS
      return {
        name,
        rows: truncated ? allRows.slice(0, PREVIEW_LIMITS.XLSX_MAX_RENDER_ROWS) : allRows,
        totalRows: allRows.length,
        truncated,
      }
    })
    if (result.length === 0) {
      throw new Error(t('preview.xlsx.emptyWorkbook'))
    }
    return result
  }, [t])

  /** 渲染pptx到容器(依赖pptx-preview,由调用方确保容器已挂载且已布局) */
  const renderPptx = useCallback(async (fileId: string, container: HTMLDivElement) => {
    const blob = await fileApi.downloadFile(fileId)
    const { init } = await loadPptxRenderer()
    const data = await blob.arrayBuffer()
    // 下载/加载期间已切换文件: 丢弃旧结果,避免覆盖新文件内容
    if (currentFileIdRef.current !== fileId) return
    // 切文件时容器被复用: 旧预览器持有echarts实例与事件回调,必须先销毁再重建,否则残留旧幻灯片
    pptxPreviewerRef.current?.destroy()
    pptxPreviewerRef.current = null
    container.innerHTML = ''
    // 传width不传height: 幻灯片按容器宽度等比缩放并纵向排列,纵向滚动交给外层ScrollArea
    const previewer = init(container, { width: container.clientWidth, mode: 'list' })
    pptxPreviewerRef.current = previewer
    await previewer.preview(data)
  }, [])

  // 加载文件内容(按预览类型分发)
  const loadFileContent = useCallback(async (fileId: string, type: PreviewKind) => {
    if (type === 'unsupported') {
      return
    }

    const requestId = ++loadTokenRef.current
    /** 当前请求仍是活跃请求: 文件已切换时旧结果一律丢弃 */
    const isCurrent = () => loadTokenRef.current === requestId

    setLoading(true)
    setError(null)
    setContent(null)
    setPreviewUrl(null)
    setPdfData(null)
    setSheets([])
    setTextTruncated(false)

    try {
      if (type === 'image') {
        const url = await resolveUrl(fileId)
        if (!isCurrent()) {
          URL.revokeObjectURL(url)
          return
        }
        setPreviewUrl(url)
      } else if (type === 'pdf') {
        // 桌面网页端沿用浏览器内建PDF预览(iframe);
        // 移动端浏览器不支持iframe内嵌PDF(提示"需要其他应用打开"/空白),
        // 改为下载原始字节交由 PdfPreview 用 pdf.js 画布渲染
        if (isMobile) {
          const blob = await fileApi.downloadFile(fileId)
          const buffer = await blob.arrayBuffer()
          if (!isCurrent()) return
          setPdfData(buffer)
        } else {
          const url = await buildTypedBlobUrl(fileId, 'application/pdf')
          if (!isCurrent()) {
            URL.revokeObjectURL(url)
            return
          }
          setPreviewUrl(url)
        }
      } else if (type === 'html') {
        // 直链附带response-content-disposition=attachment(友好文件名下载头),
        // iframe中的html遇该头会触发下载而非渲染;blob URL无disposition语义。
        // 以字节重建blob并显式声明text/html: 历史文件mime记录为空时响应
        // Content-Type退化为text/plain,iframe会显示源码而非渲染网页
        const url = await buildTypedBlobUrl(fileId, 'text/html; charset=utf-8')
        if (!isCurrent()) {
          URL.revokeObjectURL(url)
          return
        }
        setPreviewUrl(url)
      } else if (type === 'text' || type === 'markdown') {
        // 大文件只读前512KB(防blob.text()全量解码+全量渲染卡死主线程);markdown 读取链路相同
        const blob = await fileApi.downloadFile(fileId)
        const oversized = blob.size > PREVIEW_LIMITS.TEXT_MAX_BYTES
        const slice = oversized ? blob.slice(0, PREVIEW_LIMITS.TEXT_MAX_BYTES) : blob
        const text = await slice.text()
        if (!isCurrent()) return
        setContent(text)
        setTextTruncated(oversized)
      } else if (type === 'docx') {
        // docx渲染需容器已挂载,延后到effect中执行(此处仅慢文档提示)
        if (fileSize > PREVIEW_LIMITS.DOCX_SLOW_HINT_BYTES) {
          toast.info(t('preview.docx.slowHint'))
        }
      } else if (type === 'pptx') {
        // pptx渲染需容器已挂载,延后到effect中执行(此处仅慢演示文稿提示)
        if (fileSize > PREVIEW_LIMITS.PPTX_SLOW_HINT_BYTES) {
          toast.info(t('preview.pptx.slowHint'))
        }
      } else if (type === 'xlsx') {
        const result = await parseXlsx(fileId)
        if (!isCurrent()) return
        setSheets(result)
        setActiveSheet(0)
      }
    } catch (err) {
      if (!isCurrent()) return
      const msg = err instanceof Error ? err.message : t('preview.error.loadFailed')
      setError(msg)
      toast.error(msg)
    } finally {
      if (isCurrent()) {
        setLoading(false)
      }
    }
  }, [fileSize, isMobile, buildTypedBlobUrl, parseXlsx, resolveUrl, t])

  // 下载文件
  const handleDownload = useCallback(async () => {
    if (!file) return

    try {
      // 优先OSS直链: 浏览器直连下载,绕开API中转(根治大文件代理下载超时504)
      try {
        const directUrl = await fileApi.getDirectDownloadUrl(file.id)
        const a = document.createElement('a')
        a.href = directUrl
        // 同源时download属性生效;跨域由直链内置的response-content-disposition参数兜底
        a.download = file.filename
        document.body.appendChild(a)
        a.click()
        document.body.removeChild(a)
        toast.success(t('preview.download.success', { filename: file.filename }))
        return
      } catch {
        // 直链不可用(同步中/URL乱码): 回退代理下载
      }

      const blob = await fileApi.downloadFile(file.id)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = file.filename
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
      toast.success(t('preview.download.success', { filename: file.filename }))
    } catch (err) {
      const msg = err instanceof Error ? err.message : t('preview.download.failed')
      toast.error(t('preview.download.failedWithDetail', { message: msg }))
    }
  }, [file, t])

  // 记录当前文件id供异步渲染校验(先于内容加载effect执行)
  useEffect(() => {
    currentFileIdRef.current = file?.id ?? null
  }, [file?.id])

  // 当文件改变时加载内容(超大xlsx/docx跳过前端解析,直接引导下载)
  // 切换/关闭文件时同步失效旧请求,并清空上一文件的预览状态,避免旧结果回填
  useEffect(() => {
    const fileId = file?.id
    loadTokenRef.current += 1
    if (!fileId || blockedBySize || kind === 'unsupported') {
      deferTask(() => {
        setContent(null)
        setPreviewUrl(null)
        setPdfData(null)
        setSheets([])
        setError(null)
        setTextTruncated(false)
        setLoading(false)
      })
      return
    }
    deferTask(() => loadFileContent(fileId, kind))
  }, [file?.id, kind, blockedBySize, loadFileContent])

  // docx容器挂载且非loading时渲染(容器引用稳定后才能执行renderAsync;超限不渲染)
  useEffect(() => {
    const container = docxContainerRef.current
    if (kind !== 'docx' || blockedBySize || loading || error || !file?.id || !container) {
      return
    }
    if (docxRenderedRef.current?.container === container && docxRenderedRef.current.fileId === file.id) {
      return // 已渲染( StrictMode 双执行防护 )
    }
    docxRenderedRef.current = { container, fileId: file.id }
    renderDocx(file.id, container).catch((err) => {
      if (currentFileIdRef.current !== file.id) return
      const msg = err instanceof Error ? err.message : t('preview.docx.renderFailed')
      setError(msg)
      toast.error(msg)
    })
  }, [kind, blockedBySize, loading, error, file, renderDocx, t])

  // 清理函数：关闭时释放资源(直链URL非blob对象,revoke为静默no-op,统一调用无害)
  useEffect(() => {
    return () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl)
      }
    }
  }, [previewUrl])

  // pptx容器挂载且非loading时渲染(容器引用稳定后才能init;超限不渲染)
  useEffect(() => {
    const container = pptxContainerRef.current
    if (kind !== 'pptx' || blockedBySize || loading || error || !file?.id || !container) {
      return
    }
    if (pptxRenderedRef.current?.container === container && pptxRenderedRef.current.fileId === file.id) {
      return // 已渲染( StrictMode 双执行防护 )
    }
    pptxRenderedRef.current = { container, fileId: file.id }
    renderPptx(file.id, container).catch((err) => {
      if (currentFileIdRef.current !== file.id) return
      const msg = err instanceof Error ? err.message : t('preview.pptx.renderFailed')
      setError(msg)
      toast.error(msg)
    })
  }, [kind, blockedBySize, loading, error, file, renderPptx, t])

  // 关闭/卸载时释放pptx渲染器(库内部注册了echarts实例与全局回调)
  useEffect(() => {
    return () => {
      pptxPreviewerRef.current?.destroy()
      pptxPreviewerRef.current = null
    }
  }, [])

  if (!file) {
    return null
  }

  return (
    <div className="flex flex-col h-full bg-card border-l border-border">
      {/* 头部：文件名 + 操作按钮 - 添加背景色区分 */}
      <div className="flex items-center justify-between gap-3 px-4 py-3 border-b border-border bg-muted flex-shrink-0">
        <div className="flex items-center gap-3 min-w-0 flex-1">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-info-100 dark:bg-info-950/40 text-info-600 dark:text-info-400">
            <FileText size={16} />
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium text-foreground truncate">{file.filename}</p>
            <p className="text-xs text-muted-foreground">
              {file.extension.replace(/^\./, '')} · {formatFileSize(file.size)}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1 flex-shrink-0">
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={handleDownload}
            aria-label={t('preview.header.download')}
            className="cursor-pointer"
          >
            <Download size={16} />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={onClose}
            aria-label={t('preview.header.close')}
            className="cursor-pointer"
          >
            <X size={16} />
          </Button>
        </div>
      </div>

      {/* xlsx工作表切换标签 */}
      {kind === 'xlsx' && sheets.length > 1 && !loading && !error && (
        <div className="flex items-center gap-1 px-4 py-2 border-b border-border overflow-x-auto flex-shrink-0 bg-card">
          {sheets.map((sheet, index) => (
            <button
              key={sheet.name}
              onClick={() => setActiveSheet(index)}
              className={
                index === activeSheet
                  ? 'px-3 py-1 text-xs rounded-md bg-info-100 dark:bg-info-950/40 text-info-700 dark:text-info-300 font-medium whitespace-nowrap'
                  : 'px-3 py-1 text-xs rounded-md text-muted-foreground hover:bg-accent whitespace-nowrap'
              }
            >
              {sheet.name}
            </button>
          ))}
        </div>
      )}

      {/* 内容区域 */}
      <div className="flex-1 overflow-hidden">
        {loading && (
          <div className="flex items-center justify-center h-full">
            <p className="text-sm text-muted-foreground">{t('common.loading')}</p>
          </div>
        )}

        {error && !loading && (
          <div className="flex items-center justify-center h-full px-6">
            <p className="text-sm text-destructive">{error}</p>
          </div>
        )}

        {(!loading && !error && kind === 'unsupported') || (blockedBySize && !loading && !error) ? (
          <div className="flex flex-col items-center justify-center h-full px-6 gap-4">
            <div className="flex h-16 w-16 items-center justify-center rounded-full bg-muted text-muted-foreground">
              <FileText size={32} />
            </div>
            <div className="text-center">
              <p className="text-sm text-foreground font-medium">
                {blockedBySize
                  ? t('preview.unsupported.tooLarge')
                  : t('preview.unsupported.hint')}
              </p>
              <p className="text-xs text-muted-foreground mt-1">
                {t('preview.unsupported.downloadHint')}
              </p>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={handleDownload}
              className="gap-2"
            >
              <Download size={16} />
              {t('preview.unsupported.downloadAction')}
            </Button>
          </div>
        ) : null}

        {!loading && !error && kind === 'image' && previewUrl && (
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
        )}

        {!loading && !error && kind === 'pdf' && isMobile && pdfData && (
          // 移动端: pdf.js画布渲染, 不依赖浏览器内建PDF插件
          <ScrollArea className="h-full">
            <div className="p-3">
              <PdfPreview data={pdfData} />
            </div>
          </ScrollArea>
        )}

        {!loading && !error && kind === 'pdf' && !isMobile && previewUrl && (
          // 桌面网页端: 沿用浏览器内建PDF预览
          <iframe
            src={previewUrl}
            title={file.filename}
            className="w-full h-full border-0"
          />
        )}

        {!loading && !error && kind === 'html' && previewUrl && (
          // sandbox仅放行脚本(自包含报告的内联图表交互);opaque origin隔离,
          // 禁止same-origin/顶层导航/表单提交,杜绝agent生成内容逃逸预览沙箱
          <iframe
            src={previewUrl}
            title={file.filename}
            sandbox="allow-scripts"
            referrerPolicy="no-referrer"
            className="w-full h-full border-0 bg-white"
          />
        )}

        {!loading && !error && kind === 'docx' && (
          <ScrollArea className="h-full">
            {/* docx-preview渲染目标: 分页纸张样式由库内嵌,外层提供灰底衬托 */}
            <div ref={docxContainerRef} className="docx-preview-container bg-muted p-4 min-h-full" />
            {/* 纸张宽度常超出面板宽度,需横向滚动条(docx表格/宽页面不被裁剪) */}
            <ScrollBar orientation="horizontal" />
          </ScrollArea>
        )}

        {!loading && !error && kind === 'xlsx' && sheets.length > 0 && (
          <ScrollArea className="h-full">
            <div className="p-4 xlsx-preview-table">
              <table>
                <thead>
                  <tr>
                    {(sheets[activeSheet].rows[0] ?? []).map((cell, i) => (
                      <th key={i} title={cellTooltip(cell)}>{cell}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {sheets[activeSheet].rows.slice(1).map((row, ri) => (
                    <tr key={ri}>
                      {row.map((cell, ci) => (
                        <td key={ci} title={cellTooltip(cell)}>{cell}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              {sheets[activeSheet].truncated && (
                <p className="mt-3 mb-1 text-xs text-muted-foreground">
                  {t('preview.xlsx.truncated', {
                    total: sheets[activeSheet].totalRows.toLocaleString(),
                    limit: PREVIEW_LIMITS.XLSX_MAX_RENDER_ROWS,
                  })}
                </p>
              )}
            </div>
            {/* 列数多时表格宽度超出面板宽度,需横向滚动条(否则右侧列被裁剪) */}
            <ScrollBar orientation="horizontal" />
          </ScrollArea>
        )}

        {!loading && !error && kind === 'pptx' && (
          <ScrollArea className="h-full">
            {/* pptx-preview渲染目标: 幻灯片宽度取容器实测宽度(容器不留横向内边距,否则等比缩放后会撑出横向溢出) */}
            <div ref={pptxContainerRef} className="pptx-preview-container bg-muted py-4 min-h-full" />
            {/* 面板宽度收窄后幻灯片比容器宽,保留横向滚动条避免内容被裁剪 */}
            <ScrollBar orientation="horizontal" />
          </ScrollArea>
        )}

        {!loading && !error && (kind === 'text' || kind === 'markdown') && content !== null && (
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
        )}
      </div>
    </div>
  )
}
