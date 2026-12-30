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

import { beforeEach, describe, expect, it, vi } from 'vitest'
import { PREVIEW_LIMITS } from '@/lib/files/file-preview'
import {
  applyPreviewOutcome,
  loadPreviewOutcome,
  type PreviewLoadContext,
  type PreviewLoadOutcome,
  type SheetPreviewData,
} from './file-preview-loaders'

const revokeObjectURL = vi.fn()
Object.defineProperty(URL, 'revokeObjectURL', {
  configurable: true,
  writable: true,
  value: revokeObjectURL,
})

beforeEach(() => {
  revokeObjectURL.mockClear()
})

const SHEETS: SheetPreviewData[] = [
  { name: 'Sheet1', rows: [['A', 'B'], ['1', '2']], totalRows: 2, truncated: false },
]

/** 构造默认依赖全部成功的加载上下文 */
function makeContext(overrides: Partial<PreviewLoadContext> = {}): PreviewLoadContext {
  return {
    fileId: 'file-1',
    isCurrent: () => true,
    isMobile: false,
    resolveUrl: vi.fn(async () => 'https://oss.example/preview.png'),
    buildTypedBlobUrl: vi.fn(async () => 'blob:typed'),
    downloadFile: vi.fn(async () => new Blob(['hello'], { type: 'text/plain' })),
    parseXlsx: vi.fn(async () => SHEETS),
    ...overrides,
  }
}

describe('loadPreviewOutcome 按类型加载', () => {
  it('图片优先使用 resolveUrl 返回的直链', async () => {
    const context = makeContext()
    await expect(loadPreviewOutcome('image', context)).resolves.toEqual({
      type: 'url',
      url: 'https://oss.example/preview.png',
    })
    expect(context.resolveUrl).toHaveBeenCalledWith('file-1')
    expect(revokeObjectURL).not.toHaveBeenCalled()
  })

  it('图片加载完成后文件已切换时丢弃并释放 URL', async () => {
    const context = makeContext({ isCurrent: () => false })
    await expect(loadPreviewOutcome('image', context)).resolves.toBeNull()
    expect(revokeObjectURL).toHaveBeenCalledWith('https://oss.example/preview.png')
  })

  it('桌面端 PDF 以 application/pdf 重建 blob URL', async () => {
    const context = makeContext()
    await expect(loadPreviewOutcome('pdf', context)).resolves.toEqual({
      type: 'url',
      url: 'blob:typed',
    })
    expect(context.buildTypedBlobUrl).toHaveBeenCalledWith('file-1', 'application/pdf')
    expect(context.downloadFile).not.toHaveBeenCalled()
  })

  it('桌面端 PDF 过期结果释放 blob URL', async () => {
    const context = makeContext({ isCurrent: () => false })
    await expect(loadPreviewOutcome('pdf', context)).resolves.toBeNull()
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:typed')
  })

  it('移动端 PDF 返回原始字节', async () => {
    const context = makeContext({ isMobile: true })
    const outcome = await loadPreviewOutcome('pdf', context)
    expect(outcome?.type).toBe('pdfBytes')
    if (outcome?.type === 'pdfBytes') {
      expect(new TextDecoder().decode(outcome.data)).toBe('hello')
    }
    expect(context.buildTypedBlobUrl).not.toHaveBeenCalled()
  })

  it('移动端 PDF 过期结果返回 null 且不释放 URL', async () => {
    const context = makeContext({ isMobile: true, isCurrent: () => false })
    await expect(loadPreviewOutcome('pdf', context)).resolves.toBeNull()
    expect(revokeObjectURL).not.toHaveBeenCalled()
  })

  it('HTML 以 text/html; charset=utf-8 重建 blob URL', async () => {
    const context = makeContext()
    await expect(loadPreviewOutcome('html', context)).resolves.toEqual({
      type: 'url',
      url: 'blob:typed',
    })
    expect(context.buildTypedBlobUrl).toHaveBeenCalledWith('file-1', 'text/html; charset=utf-8')
  })

  it('文本与 markdown 共用读取链路并返回完整内容', async () => {
    const context = makeContext()
    await expect(loadPreviewOutcome('text', context)).resolves.toEqual({
      type: 'text',
      content: 'hello',
      truncated: false,
    })
    await expect(loadPreviewOutcome('markdown', context)).resolves.toEqual({
      type: 'text',
      content: 'hello',
      truncated: false,
    })
  })

  it('超限文本只读取上限字节并标记截断', async () => {
    const oversized = new Blob(['a'.repeat(PREVIEW_LIMITS.TEXT_MAX_BYTES + 32)])
    const context = makeContext({ downloadFile: vi.fn(async () => oversized) })
    const outcome = await loadPreviewOutcome('text', context)
    expect(outcome).not.toBeNull()
    if (outcome?.type === 'text') {
      expect(outcome.content.length).toBe(PREVIEW_LIMITS.TEXT_MAX_BYTES)
      expect(outcome.truncated).toBe(true)
    }
  })

  it('文本加载完成后文件已切换时返回 null', async () => {
    const context = makeContext({ isCurrent: () => false })
    await expect(loadPreviewOutcome('text', context)).resolves.toBeNull()
  })

  it('xlsx 解析结果透传工作表数据', async () => {
    const context = makeContext()
    await expect(loadPreviewOutcome('xlsx', context)).resolves.toEqual({
      type: 'sheets',
      sheets: SHEETS,
    })
    expect(context.parseXlsx).toHaveBeenCalledWith('file-1')
  })

  it('xlsx 加载完成后文件已切换时返回 null', async () => {
    const context = makeContext({ isCurrent: () => false })
    await expect(loadPreviewOutcome('xlsx', context)).resolves.toBeNull()
  })
})

describe('applyPreviewOutcome 状态写入', () => {
  function makeSetters() {
    return {
      setPreviewUrl: vi.fn(),
      setPdfData: vi.fn(),
      setContent: vi.fn(),
      setTextTruncated: vi.fn(),
      setSheets: vi.fn(),
      setActiveSheet: vi.fn(),
    }
  }

  it('url 结果只写入 previewUrl', () => {
    const setters = makeSetters()
    applyPreviewOutcome({ type: 'url', url: 'blob:typed' }, setters)
    expect(setters.setPreviewUrl).toHaveBeenCalledWith('blob:typed')
    expect(setters.setContent).not.toHaveBeenCalled()
  })

  it('pdfBytes 结果写入 pdfData', () => {
    const setters = makeSetters()
    const buffer = new ArrayBuffer(4)
    applyPreviewOutcome({ type: 'pdfBytes', data: buffer }, setters)
    expect(setters.setPdfData).toHaveBeenCalledWith(buffer)
  })

  it('text 结果同时写入内容与截断标记', () => {
    const setters = makeSetters()
    applyPreviewOutcome({ type: 'text', content: 'abc', truncated: true }, setters)
    expect(setters.setContent).toHaveBeenCalledWith('abc')
    expect(setters.setTextTruncated).toHaveBeenCalledWith(true)
  })

  it('sheets 结果写入工作表并重置激活下标', () => {
    const setters = makeSetters()
    const outcome: PreviewLoadOutcome = { type: 'sheets', sheets: SHEETS }
    applyPreviewOutcome(outcome, setters)
    expect(setters.setSheets).toHaveBeenCalledWith(SHEETS)
    expect(setters.setActiveSheet).toHaveBeenCalledWith(0)
  })
})
