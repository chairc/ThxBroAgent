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

import type { ReactNode } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import {
  FilePreviewContent,
  shouldShowSheetTabs,
  type FilePreviewContentProps,
} from './file-preview-content'
import type { SheetPreviewData } from './file-preview-loaders'

vi.mock('@/components/ui/scroll-area', () => ({
  ScrollArea: ({ className, children }: { className?: string; children?: ReactNode }) => (
    <div data-testid="scroll-area" className={className}>{children}</div>
  ),
  ScrollBar: ({ orientation }: { orientation?: string }) => (
    <span data-testid="scroll-bar" data-orientation={orientation} />
  ),
}))

vi.mock('@/components/preview/pdf-preview', () => ({
  PdfPreview: ({ data }: { data: ArrayBuffer }) => (
    <div data-testid="pdf-preview" data-bytes={data.byteLength} />
  ),
}))

vi.mock('@/components/markdown/markdown-content', () => ({
  MarkdownContent: ({ content, className }: { content: string; className?: string }) => (
    <div data-testid="markdown-content" className={className}>{content}</div>
  ),
}))

const SHEETS: SheetPreviewData[] = [
  {
    name: 'Sheet1',
    rows: [['HeaderA', 'B'], ['value', 'a-very-long-cell-value-over-20-chars']],
    totalRows: 12,
    truncated: true,
  },
]

/** 构造默认状态的内容区域属性 */
function makeProps(overrides: Partial<FilePreviewContentProps> = {}): FilePreviewContentProps {
  return {
    file: { id: 'file-1', filename: 'report.pdf', extension: '.pdf', size: 1024 },
    kind: 'pdf',
    loading: false,
    error: null,
    blockedBySize: false,
    isMobile: false,
    previewUrl: null,
    pdfData: null,
    content: null,
    textTruncated: false,
    sheets: [],
    activeSheet: 0,
    docxContainerRef: { current: null },
    pptxContainerRef: { current: null },
    onDownload: vi.fn(),
    t: (key) => key,
    ...overrides,
  }
}

describe('FilePreviewContent 状态分支', () => {
  it('加载中只展示加载文案', () => {
    const { container } = render(<FilePreviewContent {...makeProps({ loading: true, error: '旧错误' })} />)
    expect(screen.getByText('common.loading')).toBeInTheDocument()
    expect(screen.queryByText('旧错误')).not.toBeInTheDocument()
    expect(container.firstElementChild?.className).toBe('flex-1 overflow-hidden')
  })

  it('加载失败展示错误信息', () => {
    render(<FilePreviewContent {...makeProps({ error: '加载失败' })} />)
    expect(screen.getByText('加载失败')).toBeInTheDocument()
  })

  it('不支持类型展示提示并触发下载回调', () => {
    const onDownload = vi.fn()
    render(<FilePreviewContent {...makeProps({ kind: 'unsupported', onDownload })} />)
    expect(screen.getByText('preview.unsupported.hint')).toBeInTheDocument()
    expect(screen.getByText('preview.unsupported.downloadHint')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'preview.unsupported.downloadAction' }))
    expect(onDownload).toHaveBeenCalledTimes(1)
  })

  it('超限文件展示过大提示, 且超限 docx 仍保留渲染容器', () => {
    const { container } = render(
      <FilePreviewContent
        {...makeProps({
          kind: 'docx',
          blockedBySize: true,
          file: { id: 'file-2', filename: 'big.docx', extension: '.docx', size: 1 },
        })}
      />
    )
    expect(screen.getByText('preview.unsupported.tooLarge')).toBeInTheDocument()
    expect(container.querySelector('.docx-preview-container')).not.toBeNull()
    expect(screen.getByTestId('scroll-bar')).toHaveAttribute('data-orientation', 'horizontal')
  })
})

describe('FilePreviewContent 按类型渲染', () => {
  it('图片类型用文件名作为 alt, 无 URL 时不渲染', () => {
    const { rerender, container } = render(
      <FilePreviewContent
        {...makeProps({
          kind: 'image',
          previewUrl: 'https://oss.example/a.png',
          file: { id: 'file-3', filename: 'a.png', extension: '.png', size: 10 },
        })}
      />
    )
    const img = screen.getByRole('img')
    expect(img).toHaveAttribute('src', 'https://oss.example/a.png')
    expect(img).toHaveAttribute('alt', 'a.png')

    rerender(<FilePreviewContent {...makeProps({ kind: 'image', previewUrl: null })} />)
    expect(container.querySelector('img')).toBeNull()
  })

  it('桌面端 PDF 使用 iframe 内嵌预览', () => {
    render(
      <FilePreviewContent
        {...makeProps({ previewUrl: 'blob:pdf', isMobile: false, file: { id: 'f', filename: 'doc.pdf', extension: '.pdf', size: 1 } })}
      />
    )
    const frame = screen.getByTitle('doc.pdf')
    expect(frame.tagName).toBe('IFRAME')
    expect(frame).toHaveAttribute('src', 'blob:pdf')
    expect(frame).toHaveAttribute('class', 'w-full h-full border-0')
  })

  it('移动端 PDF 使用画布组件渲染原始字节', () => {
    render(
      <FilePreviewContent
        {...makeProps({ isMobile: true, pdfData: new ArrayBuffer(8) })}
      />
    )
    expect(screen.getByTestId('pdf-preview')).toHaveAttribute('data-bytes', '8')
  })

  it('HTML 预览保留 sandbox 与 no-referrer 安全属性', () => {
    render(
      <FilePreviewContent
        {...makeProps({
          kind: 'html',
          previewUrl: 'blob:html',
          file: { id: 'f', filename: 'report.html', extension: '.html', size: 1 },
        })}
      />
    )
    const frame = screen.getByTitle('report.html')
    expect(frame).toHaveAttribute('sandbox', 'allow-scripts')
    expect(frame).toHaveAttribute('referrerpolicy', 'no-referrer')
    expect(frame).toHaveAttribute('class', 'w-full h-full border-0 bg-white')
  })

  it('xlsx 渲染当前工作表并展示截断提示', () => {
    render(
      <FilePreviewContent
        {...makeProps({ kind: 'xlsx', sheets: SHEETS, activeSheet: 0 })}
      />
    )
    expect(screen.getByRole('columnheader', { name: 'HeaderA' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'value' })).toBeInTheDocument()
    expect(screen.getByText('preview.xlsx.truncated')).toBeInTheDocument()
    const longCell = screen.getByRole('cell', { name: 'a-very-long-cell-value-over-20-chars' })
    expect(longCell).toHaveAttribute('title', 'a-very-long-cell-value-over-20-chars')
    expect(screen.getByRole('cell', { name: 'value' })).not.toHaveAttribute('title')
  })

  it('xlsx 无工作表数据时不渲染内容', () => {
    const { container } = render(<FilePreviewContent {...makeProps({ kind: 'xlsx', sheets: [] })} />)
    expect(container.querySelector('table')).toBeNull()
  })

  it('普通文本保留等宽源码并展示截断提示', () => {
    const { container } = render(
      <FilePreviewContent
        {...makeProps({ kind: 'text', content: 'hello', textTruncated: true })}
      />
    )
    expect(container.querySelector('pre')?.textContent).toBe('hello')
    expect(screen.getByText('preview.text.truncated')).toBeInTheDocument()
  })

  it('markdown 以富文本组件渲染', () => {
    render(
      <FilePreviewContent {...makeProps({ kind: 'markdown', content: '# title' })} />
    )
    const markdown = screen.getByTestId('markdown-content')
    expect(markdown).toHaveClass('md-preview')
    expect(markdown).toHaveTextContent('# title')
  })

  it('文本内容尚未就绪时不渲染内容', () => {
    const { container } = render(
      <FilePreviewContent {...makeProps({ kind: 'text', content: null })} />
    )
    expect(container.querySelector('pre')).toBeNull()
    expect(screen.queryByTestId('scroll-area')).not.toBeInTheDocument()
  })

  it('pptx 渲染目标容器与横向滚动条', () => {
    const { container } = render(
      <FilePreviewContent {...makeProps({ kind: 'pptx' })} />
    )
    expect(container.querySelector('.pptx-preview-container')).not.toBeNull()
    expect(screen.getByTestId('scroll-bar')).toHaveAttribute('data-orientation', 'horizontal')
  })
})

describe('shouldShowSheetTabs 工作表标签显隐', () => {
  it('仅 xlsx 多工作表且非加载/错误态时展示', () => {
    expect(shouldShowSheetTabs('xlsx', 2, false, null)).toBe(true)
    expect(shouldShowSheetTabs('xlsx', 1, false, null)).toBe(false)
    expect(shouldShowSheetTabs('xlsx', 2, true, null)).toBe(false)
    expect(shouldShowSheetTabs('xlsx', 2, false, 'boom')).toBe(false)
    expect(shouldShowSheetTabs('image', 2, false, null)).toBe(false)
  })
})
