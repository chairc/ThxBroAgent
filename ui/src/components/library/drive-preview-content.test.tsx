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

import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import type { DriveContentData } from '@/lib/api/types'
import {
  DrivePreviewContent,
  resolveDrivePreviewKind,
  type DrivePreviewContentProps,
} from './drive-preview-content'

vi.mock('@/components/markdown/markdown-content', () => ({
  MarkdownContent: ({ content }: { content: string }) => (
    <div data-testid="markdown-content">{content}</div>
  ),
}))

const CONTENT: DriveContentData = {
  entry_id: 'e1',
  text_content: '正文内容',
  char_count: 4,
  updated_at: '2026-01-01T00:00:00Z',
}

/** 构造默认状态的内容区域属性 */
function makeProps(overrides: Partial<DrivePreviewContentProps> = {}): DrivePreviewContentProps {
  return {
    kind: 'text',
    loading: false,
    entryName: 'notes.txt',
    mediaUrl: '',
    content: null,
    onDownload: vi.fn(),
    t: (key) => key,
    ...overrides,
  }
}

describe('resolveDrivePreviewKind 预览形态解析', () => {
  it('图片扩展名不区分大小写判为 image', () => {
    expect(resolveDrivePreviewKind('PNG', 'binary')).toBe('image')
    expect(resolveDrivePreviewKind('svg', 'binary')).toBe('image')
  })

  it('pdf 扩展名优先于正文类型判为 pdf', () => {
    expect(resolveDrivePreviewKind('pdf', 'markdown')).toBe('pdf')
  })

  it('非图片/PDF 时沿用正文类型', () => {
    expect(resolveDrivePreviewKind('md', 'markdown')).toBe('markdown')
    expect(resolveDrivePreviewKind('html', 'html')).toBe('html')
    expect(resolveDrivePreviewKind('txt', 'text')).toBe('text')
    expect(resolveDrivePreviewKind('docx', 'binary')).toBe('binary')
  })
})

describe('DrivePreviewContent 渲染分支', () => {
  it('加载中只展示加载文案', () => {
    render(<DrivePreviewContent {...makeProps({ loading: true, content: CONTENT })} />)

    expect(screen.getByText('library.common.loading')).toBeInTheDocument()
    expect(screen.queryByTestId('markdown-content')).not.toBeInTheDocument()
  })

  it('图片地址就绪时渲染 img, 未就绪时不渲染', () => {
    const { container, unmount } = render(
      <DrivePreviewContent
        {...makeProps({ kind: 'image', entryName: 'a.png', mediaUrl: 'https://img' })}
      />
    )
    expect(screen.getByAltText('a.png')).toHaveAttribute('src', 'https://img')
    expect(container.querySelector('img')?.className).toBe(
      'mx-auto max-h-full max-w-full rounded-md'
    )
    unmount()

    const { container: empty } = render(
      <DrivePreviewContent {...makeProps({ kind: 'image', mediaUrl: '' })} />
    )
    expect(empty).toBeEmptyDOMElement()
  })

  it('PDF 地址就绪时渲染 iframe, 未就绪时不渲染', () => {
    const { unmount } = render(
      <DrivePreviewContent
        {...makeProps({ kind: 'pdf', entryName: 'a.pdf', mediaUrl: 'https://pdf' })}
      />
    )
    const frame = screen.getByTitle('a.pdf')
    expect(frame).toHaveAttribute('src', 'https://pdf')
    expect(frame.className).toBe('h-[70vh] w-full rounded-md border')
    unmount()

    const { container: empty } = render(
      <DrivePreviewContent {...makeProps({ kind: 'pdf', mediaUrl: '' })} />
    )
    expect(empty).toBeEmptyDOMElement()
  })

  it('Markdown 正文存在时渲染 MarkdownContent, 缺失时不渲染', () => {
    const { unmount } = render(
      <DrivePreviewContent {...makeProps({ kind: 'markdown', content: CONTENT })} />
    )
    expect(screen.getByTestId('markdown-content')).toHaveTextContent('正文内容')
    unmount()

    const { container } = render(
      <DrivePreviewContent {...makeProps({ kind: 'markdown', content: null })} />
    )
    expect(container).toBeEmptyDOMElement()
  })

  it('HTML 正文以 sandbox iframe 渲染, 缺失时不渲染', () => {
    const { unmount } = render(
      <DrivePreviewContent
        {...makeProps({ kind: 'html', entryName: 'a.html', content: CONTENT })}
      />
    )
    const frame = screen.getByTitle('a.html')
    expect(frame).toHaveAttribute('sandbox', '')
    expect(frame).toHaveAttribute('srcdoc', '正文内容')
    expect(frame.className).toBe('h-[70vh] w-full rounded-md border bg-white')
    unmount()

    const { container } = render(
      <DrivePreviewContent {...makeProps({ kind: 'html', content: null })} />
    )
    expect(container).toBeEmptyDOMElement()
  })

  it('文本正文以 pre 渲染, 缺失时不渲染', () => {
    const { unmount } = render(
      <DrivePreviewContent {...makeProps({ kind: 'text', content: CONTENT })} />
    )
    expect(screen.getByText('正文内容').tagName).toBe('PRE')
    unmount()

    const { container } = render(
      <DrivePreviewContent {...makeProps({ kind: 'text', content: null })} />
    )
    expect(container).toBeEmptyDOMElement()
  })

  it('二进制文件有抽取文本时展示抽取文案与内容, 下载按钮触发回调', () => {
    const onDownload = vi.fn()
    render(
      <DrivePreviewContent
        {...makeProps({ kind: 'binary', content: CONTENT, onDownload })}
      />
    )

    expect(screen.getByText('library.preview.extractedText')).toBeInTheDocument()
    expect(screen.getByText('正文内容').tagName).toBe('PRE')
    fireEvent.click(screen.getByRole('button', { name: 'library.preview.download' }))
    expect(onDownload).toHaveBeenCalledTimes(1)
  })

  it('二进制文件无抽取文本时提示暂无预览并保留下载按钮', () => {
    const onDownload = vi.fn()
    render(
      <DrivePreviewContent
        {...makeProps({ kind: 'binary', content: null, onDownload })}
      />
    )

    expect(screen.queryByText('library.preview.extractedText')).not.toBeInTheDocument()
    expect(screen.getByText('library.preview.noPreview')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'library.preview.download' }))
    expect(onDownload).toHaveBeenCalledTimes(1)
  })
})
