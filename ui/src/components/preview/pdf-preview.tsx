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

import { useEffect, useRef, useState } from 'react'
import type { PDFDocumentProxy } from 'pdfjs-dist'
import { useI18n } from '@/i18n/provider'

/** 单份文档最多渲染页数(超出提示下载查看完整内容) */
const MAX_RENDER_PAGES = 100
/** 预渲染提前量: 滚动到页面前400px就开始画, 避免出现明显空白 */
const PRELOAD_MARGIN = '400px 0px'

export type PdfPreviewProps = Readonly<{
  /** PDF原始字节(由调用方下载; pdf.js不依赖浏览器内建PDF插件) */
  data: ArrayBuffer
}>

/**
 * PDF画布预览(移动端专用)
 *
 * 移动端浏览器(Android Chrome / iOS Safari)不支持 iframe 内嵌 PDF,
 * 会提示"需要其他应用打开"; 桌面网页端仍沿用浏览器内建PDF预览。
 * 这里用 pdf.js 把每页渲染到 <canvas>, 移动端表现与桌面一致。
 *
 * 逐页懒渲染: 先按各页尺寸铺占位块保证滚动高度稳定, 滚动到附近才真正绘制,
 * 避免上百页一次性生成canvas占满手机内存。
 */
export function PdfPreview({ data }: PdfPreviewProps) {
  const { t } = useI18n()
  const containerRef = useRef<HTMLDivElement>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const container = containerRef.current
    if (!container) return

    let cancelled = false
    let doc: PDFDocumentProxy | null = null
    let observer: IntersectionObserver | null = null
    /** 进行中的渲染任务(卸载/切换文件时统一取消) */
    const renderTasks = new Set<{ cancel: () => void }>()

    container.replaceChildren()
    setLoading(true)
    setError(null)

    void (async () => {
      try {
        const pdfjs = await import('pdfjs-dist')
        // worker随构建产物打包, 不依赖外部CDN(内网/离线部署同样可用)
        pdfjs.GlobalWorkerOptions.workerSrc = new URL(
          'pdfjs-dist/build/pdf.worker.min.mjs',
          import.meta.url
        ).toString()

        // pdf.js会接管(detach)传入的ArrayBuffer, 传副本保证组件重挂载时仍可用
        doc = await pdfjs.getDocument({ data: data.slice(0) }).promise
        if (cancelled) return

        const pageCount = Math.min(doc.numPages, MAX_RENDER_PAGES)
        // 高分屏按DPR放大画布保证清晰, 上限2倍防止手机内存暴涨
        const dpr = Math.min(window.devicePixelRatio || 1, 2)
        // 以容器可用宽度为基准等比缩放(侧栏与移动端弹窗宽度不同)
        const maxWidth = Math.max(container.clientWidth, 120)

        // 占位块: 按每页等比高度铺开, 滚动高度在懒加载前后保持一致
        const slots: HTMLDivElement[] = []
        for (let pageNo = 1; pageNo <= pageCount; pageNo++) {
          if (cancelled) return
          const page = await doc.getPage(pageNo)
          if (cancelled) return
          const baseViewport = page.getViewport({ scale: 1 })
          const viewport = page.getViewport({ scale: maxWidth / baseViewport.width })
          const slot = document.createElement('div')
          slot.dataset.page = String(pageNo)
          slot.className = 'flex w-full justify-center rounded bg-white'
          slot.style.height = `${Math.floor(viewport.height)}px`
          container.appendChild(slot)
          slots.push(slot)
        }

        if (doc.numPages > MAX_RENDER_PAGES) {
          const hint = document.createElement('p')
          hint.className = 'py-2 text-center text-xs text-muted-foreground'
          hint.textContent = t('preview.pdf.truncated', {
            total: doc.numPages,
            limit: MAX_RENDER_PAGES,
          })
          container.appendChild(hint)
        }

        setLoading(false)

        /** 把单页画到对应占位块(顺序执行, 避免多页并发渲染卡顿) */
        const renderPage = async (slot: HTMLDivElement, pageNo: number) => {
          if (cancelled) return
          const page = await doc!.getPage(pageNo)
          if (cancelled) return
          const baseViewport = page.getViewport({ scale: 1 })
          const viewport = page.getViewport({ scale: maxWidth / baseViewport.width })

          const canvas = document.createElement('canvas')
          canvas.width = Math.floor(viewport.width * dpr)
          canvas.height = Math.floor(viewport.height * dpr)
          canvas.style.width = `${Math.floor(viewport.width)}px`
          canvas.style.height = `${Math.floor(viewport.height)}px`
          canvas.className = 'block rounded bg-white shadow-sm'

          const context = canvas.getContext('2d')
          if (!context) throw new Error(t('preview.pdf.canvasUnsupported'))

          slot.replaceChildren(canvas)
          slot.style.height = ''
          slot.classList.remove('bg-white')

          const task = page.render({
            canvasContext: context,
            viewport,
            transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : undefined,
          })
          renderTasks.add(task)
          await task.promise
          renderTasks.delete(task)
        }

        /** 渲染队列: IntersectionObserver回调按滚动顺序入队, 串行绘制 */
        let queue: Promise<void> = Promise.resolve()
        const enqueue = (slot: HTMLDivElement) => {
          queue = queue
            .then(() => renderPage(slot, Number(slot.dataset.page)))
            .catch((err) => {
              if (cancelled) return
              setError(err instanceof Error ? err.message : t('preview.pdf.renderFailed'))
            })
        }

        if (typeof IntersectionObserver === 'undefined') {
          // 兜底(老环境): 直接顺序渲染全部可见页
          slots.forEach(enqueue)
          await queue
          return
        }

        observer = new IntersectionObserver(
          (entries) => {
            for (const entry of entries) {
              if (!entry.isIntersecting) continue
              observer?.unobserve(entry.target)
              enqueue(entry.target as HTMLDivElement)
            }
          },
          { rootMargin: PRELOAD_MARGIN }
        )
        slots.forEach((slot) => observer!.observe(slot))
      } catch (err) {
        if (cancelled) return
        setError(err instanceof Error ? err.message : t('preview.pdf.renderFailed'))
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()

    return () => {
      cancelled = true
      observer?.disconnect()
      renderTasks.forEach((task) => task.cancel())
      renderTasks.clear()
      void doc?.destroy()
    }
  }, [data, t])

  return (
    <div className="pdf-preview-container flex w-full flex-col items-center gap-3">
      {loading && <p className="py-8 text-sm text-muted-foreground">{t('common.loading')}</p>}
      {error && <p className="px-6 py-2 text-sm text-destructive">{error}</p>}
      {/* 画布由 pdf.js 直接写入, 不经 React 管理 */}
      <div ref={containerRef} className="flex w-full flex-col items-center gap-3" />
    </div>
  )
}
