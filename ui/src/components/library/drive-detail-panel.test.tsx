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

import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import type { DriveContentData, DriveEntry } from '@/lib/api/types'
import { DriveDetailPanel, type DriveDetailPanelProps } from './drive-detail-panel'

const mocks = vi.hoisted(() => ({
  motion: { enabled: false },
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: mocks.motion.enabled }),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

// 只验证面板的分支与回调转发, 编辑器/预览用轻量替身
vi.mock('./drive-editor', () => ({
  DriveEditor: (props: {
    entry: DriveEntry
    initialContent: string
    initialUpdatedAt: string
    onSaved: (entry: DriveEntry) => void
    onClose: () => void
  }) => (
    <div
      data-testid="drive-editor"
      data-initial-content={props.initialContent}
      data-initial-updated-at={props.initialUpdatedAt}
    >
      <button type="button" onClick={props.onClose}>
        关闭编辑器
      </button>
      <button type="button" onClick={() => props.onSaved(props.entry)}>
        保存编辑器
      </button>
    </div>
  ),
}))

vi.mock('./drive-preview', () => ({
  DrivePreview: (props: {
    entry: DriveEntry
    content: DriveContentData | null
    loading: boolean
    favorite: boolean
    canWrite: boolean
    onEdit: () => void
    onDownload: () => void
    onAddToChat: () => void
    onShare: () => void
    onAgent: () => void
    onToggleFavorite: () => void
  }) => (
    <div
      data-testid="drive-preview"
      data-entry-id={props.entry.entry_id}
      data-loading={String(props.loading)}
      data-favorite={String(props.favorite)}
      data-can-write={String(props.canWrite)}
    >
      <button type="button" onClick={props.onEdit}>
        编辑
      </button>
      <button type="button" onClick={props.onDownload}>
        下载
      </button>
      <button type="button" onClick={props.onAddToChat}>
        加入对话
      </button>
      <button type="button" onClick={props.onShare}>
        共享
      </button>
      <button type="button" onClick={props.onAgent}>
        Agent
      </button>
      <button type="button" onClick={props.onToggleFavorite}>
        收藏
      </button>
    </div>
  ),
}))

const entry: DriveEntry = {
  entry_id: 'f1',
  parent_id: null,
  entry_type: 'file',
  name: 'notes.md',
  extension: 'md',
  mime_type: 'text/markdown',
  size_bytes: 12,
  content_kind: 'markdown',
  index_status: 'ready',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

const content: DriveContentData = {
  entry_id: 'f1',
  text_content: '# 内容',
  char_count: 4,
  updated_at: '2026-01-02T00:00:00Z',
}

/** 构造详情面板默认属性 */
function makeProps(overrides: Partial<DriveDetailPanelProps> = {}): DriveDetailPanelProps {
  return {
    selected: entry,
    content: null,
    contentLoading: false,
    editing: false,
    favoriteIds: new Set<string>(),
    canWrite: true,
    onEditingChange: vi.fn(),
    onCloseSelected: vi.fn(),
    onSaved: vi.fn(),
    onDownload: vi.fn(),
    onAddToChat: vi.fn(),
    onShare: vi.fn(),
    onAgent: vi.fn(),
    onToggleFavorite: vi.fn(),
    ...overrides,
  }
}

/** 渲染详情面板并返回属性句柄 */
function renderPanel(overrides: Partial<DriveDetailPanelProps> = {}) {
  const props = makeProps(overrides)
  render(
    <I18nProvider initialLocale="zh-CN">
      <DriveDetailPanel {...props} />
    </I18nProvider>
  )
  return props
}

const originalWidth = window.innerWidth

afterEach(() => {
  window.innerWidth = originalWidth
  mocks.motion.enabled = false
})

describe('DriveDetailPanel', () => {
  it('未选中条目时不渲染任何内容', () => {
    const { container } = render(
      <I18nProvider initialLocale="zh-CN">
        <DriveDetailPanel {...makeProps({ selected: null })} />
      </I18nProvider>
    )

    expect(container).toBeEmptyDOMElement()
  })

  it('宽屏渲染分栏面板并转发预览操作与收藏状态', () => {
    window.innerWidth = 1440
    const props = renderPanel({ content, contentLoading: true, favoriteIds: new Set(['f1']) })

    expect(screen.getByRole('separator')).toBeInTheDocument()
    const preview = screen.getByTestId('drive-preview')
    expect(preview).toHaveAttribute('data-entry-id', 'f1')
    expect(preview).toHaveAttribute('data-favorite', 'true')
    expect(preview).toHaveAttribute('data-loading', 'true')
    expect(preview).toHaveAttribute('data-can-write', 'true')

    fireEvent.click(screen.getByRole('button', { name: '编辑' }))
    fireEvent.click(screen.getByRole('button', { name: '下载' }))
    fireEvent.click(screen.getByRole('button', { name: '加入对话' }))
    fireEvent.click(screen.getByRole('button', { name: '共享' }))
    fireEvent.click(screen.getByRole('button', { name: 'Agent' }))
    fireEvent.click(screen.getByRole('button', { name: '收藏' }))

    expect(props.onEditingChange).toHaveBeenCalledWith(true)
    expect(props.onDownload).toHaveBeenCalledWith(entry)
    expect(props.onAddToChat).toHaveBeenCalledWith(entry)
    expect(props.onShare).toHaveBeenCalledWith(entry)
    expect(props.onAgent).toHaveBeenCalledWith(entry)
    expect(props.onToggleFavorite).toHaveBeenCalledWith(entry)
  })

  it('有写码且编辑态的非二进制条目渲染编辑器并回传保存结果', () => {
    window.innerWidth = 1440
    const props = renderPanel({ content, editing: true })

    const editor = screen.getByTestId('drive-editor')
    expect(editor).toHaveAttribute('data-initial-content', '# 内容')
    expect(editor).toHaveAttribute('data-initial-updated-at', '2026-01-02T00:00:00Z')
    expect(screen.queryByTestId('drive-preview')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: '保存编辑器' }))
    expect(props.onSaved).toHaveBeenCalledWith(entry)

    // 宽屏关闭编辑器只退出编辑态, 不清空选中
    fireEvent.click(screen.getByRole('button', { name: '关闭编辑器' }))
    expect(props.onEditingChange).toHaveBeenCalledWith(false)
    expect(props.onCloseSelected).not.toHaveBeenCalled()
  })

  it('无写码时即使在编辑态也回落到只读预览', () => {
    window.innerWidth = 1440
    renderPanel({ editing: true, canWrite: false })

    expect(screen.getByTestId('drive-preview')).toHaveAttribute('data-can-write', 'false')
    expect(screen.queryByTestId('drive-editor')).toBeNull()
  })

  it('二进制条目在编辑态下不渲染编辑器', () => {
    window.innerWidth = 1440
    const binaryEntry: DriveEntry = {
      ...entry,
      entry_id: 'b1',
      name: 'report.docx',
      extension: 'docx',
      content_kind: 'binary',
    }
    renderPanel({ selected: binaryEntry, editing: true })

    expect(screen.getByTestId('drive-preview')).toHaveAttribute('data-entry-id', 'b1')
    expect(screen.queryByTestId('drive-editor')).toBeNull()
  })

  it('窄屏渲染全屏覆盖层, 返回按钮清空选中', () => {
    window.innerWidth = 375
    const props = renderPanel()

    expect(screen.queryByRole('separator')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: '返回' }))
    expect(props.onCloseSelected).toHaveBeenCalledTimes(1)
  })

  it('窄屏关闭编辑器先退出编辑态再清空选中', () => {
    window.innerWidth = 375
    const props = renderPanel({ editing: true })

    fireEvent.click(screen.getByRole('button', { name: '关闭编辑器' }))
    expect(props.onEditingChange).toHaveBeenCalledWith(false)
    expect(props.onCloseSelected).toHaveBeenCalledTimes(1)
  })

  it('开启动效时为面板追加淡入类, 关闭时零动画', () => {
    window.innerWidth = 1440
    mocks.motion.enabled = true
    const { unmount } = render(
      <I18nProvider initialLocale="zh-CN">
        <DriveDetailPanel {...makeProps()} />
      </I18nProvider>
    )
    const panel = screen.getByRole('separator').parentElement as HTMLElement
    expect(panel.className).toContain('motion-fade-up')
    unmount()

    mocks.motion.enabled = false
    render(
      <I18nProvider initialLocale="zh-CN">
        <DriveDetailPanel {...makeProps()} />
      </I18nProvider>
    )
    const plain = screen.getByRole('separator').parentElement as HTMLElement
    expect(plain.className).not.toContain('motion-fade-up')
  })
})
