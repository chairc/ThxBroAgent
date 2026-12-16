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
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { ApiError } from '@/lib/api/fetch'
import type { DriveEntry } from '@/lib/api/types'
import { DriveEditor } from './drive-editor'

const mocks = vi.hoisted(() => ({
  saveContent: vi.fn(),
  toast: { success: vi.fn(), error: vi.fn() },
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/lib/api/drive', () => ({
  driveApi: { saveContent: mocks.saveContent },
}))

vi.mock('sonner', () => ({ toast: mocks.toast }))

vi.mock('next-themes', () => ({
  useTheme: () => ({ resolvedTheme: 'light' }),
}))

vi.mock('@/lib/api/fetch', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api/fetch')>()
  return { ...actual, ApiError: actual.ApiError }
})

// CodeMirror 在 jsdom 下依赖较多浏览器 API, 用 textarea 等价替换以验证保存逻辑
vi.mock('@uiw/react-codemirror', () => ({
  default: ({
    value,
    onChange,
  }: {
    value: string
    onChange: (value: string) => void
  }) => (
    <textarea
      aria-label="codemirror"
      value={value}
      onChange={(event) => onChange(event.target.value)}
    />
  ),
}))

vi.mock('@codemirror/lang-markdown', () => ({ markdown: () => [] }))
vi.mock('@codemirror/lang-html', () => ({ html: () => [] }))

const entry: DriveEntry = {
  entry_id: 'e1',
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

/** 渲染编辑器 */
function renderEditor(onSaved = vi.fn()) {
  render(
    <I18nProvider initialLocale="zh-CN">
      <DriveEditor
        entry={entry}
        initialContent="# 标题"
        initialUpdatedAt="2026-01-01T00:00:00Z"
        onSaved={onSaved}
        onClose={vi.fn()}
      />
    </I18nProvider>
  )
  return onSaved
}

describe('DriveEditor', () => {
  beforeEach(() => {
    mocks.saveContent.mockReset()
    mocks.toast.success.mockReset()
    mocks.toast.error.mockReset()
  })

  it('无修改时保存按钮禁用, 修改后可保存并回传最新条目', async () => {
    const updated = { ...entry, updated_at: '2026-01-02T00:00:00Z' }
    mocks.saveContent.mockResolvedValue(updated)
    const onSaved = renderEditor()

    const save = screen.getByRole('button', { name: '保存' })
    expect(save).toBeDisabled()

    fireEvent.change(screen.getByLabelText('codemirror'), {
      target: { value: '# 新标题' },
    })
    expect(save).not.toBeDisabled()

    fireEvent.click(save)
    await waitFor(() =>
      expect(mocks.saveContent).toHaveBeenCalledWith('e1', {
        content: '# 新标题',
        base_updated_at: '2026-01-01T00:00:00Z',
      })
    )
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(updated))
  })

  it('版本冲突(409)时提示重新加载', async () => {
    mocks.saveContent.mockRejectedValue(new ApiError(409, 'conflict'))
    renderEditor()

    fireEvent.change(screen.getByLabelText('codemirror'), {
      target: { value: '# 冲突' },
    })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() =>
      expect(mocks.toast.error).toHaveBeenCalledWith('文件已被修改，请重新加载后再保存。')
    )
  })

  it('Markdown 预览复用渲染器', () => {
    renderEditor()

    fireEvent.click(screen.getByRole('button', { name: '预览' }))

    expect(screen.getByText('标题', { selector: 'h1' })).toBeInTheDocument()
    expect(screen.queryByLabelText('codemirror')).toBeNull()
  })

  it('HTML 预览使用 sandbox iframe 隔离脚本', () => {
    render(
      <I18nProvider initialLocale="zh-CN">
        <DriveEditor
          entry={{ ...entry, name: 'page.html', content_kind: 'html' }}
          initialContent="<p>hi</p>"
          initialUpdatedAt="2026-01-01T00:00:00Z"
          onSaved={vi.fn()}
          onClose={vi.fn()}
        />
      </I18nProvider>
    )

    fireEvent.click(screen.getByRole('button', { name: '预览' }))

    const frame = screen.getByTitle('page.html')
    expect(frame.tagName).toBe('IFRAME')
    expect(frame).toHaveAttribute('sandbox', '')
  })
})
