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
import type { DriveEntry } from '@/lib/api/types'
import { DriveTree } from './drive-tree'

const mocks = vi.hoisted(() => ({ listEntries: vi.fn() }))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/lib/api/drive', () => ({
  driveApi: { listEntries: mocks.listEntries },
}))

/** 构造文件夹节点 */
function folder(entryId: string, parentId: string | null, name: string): DriveEntry {
  return {
    entry_id: entryId,
    parent_id: parentId,
    entry_type: 'folder',
    name,
    extension: '',
    mime_type: '',
    size_bytes: 0,
    content_kind: 'binary',
    index_status: 'ready',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  }
}

const rootFolder = folder('root1', null, 'Docs')
const childFolder = folder('child1', 'root1', 'Sub')
const grandChildFolder = folder('grand1', 'child1', 'Deep')

/** 渲染文件夹树, 返回交互回调与重渲染入口 */
function renderTree(props: { currentFolderId: string | null; currentPathIds: string[] }) {
  const onSelectRoot = vi.fn()
  const onSelectFolder = vi.fn()
  const renderWith = (next: { currentFolderId: string | null; currentPathIds: string[] }) => (
    <I18nProvider initialLocale="zh-CN">
      <DriveTree
        currentFolderId={next.currentFolderId}
        currentPathIds={next.currentPathIds}
        onSelectRoot={onSelectRoot}
        onSelectFolder={onSelectFolder}
        refreshKey={0}
      />
    </I18nProvider>
  )
  const view = render(renderWith(props))
  return {
    onSelectRoot,
    onSelectFolder,
    rerender: (next: { currentFolderId: string | null; currentPathIds: string[] }) =>
      view.rerender(renderWith(next)),
  }
}

describe('DriveTree', () => {
  beforeEach(() => {
    mocks.listEntries.mockReset()
    mocks.listEntries.mockImplementation(
      async (params?: { parent_id?: string | null }) => {
        if (params?.parent_id === 'root1') return { entries: [childFolder], total: 1 }
        if (params?.parent_id === 'child1') return { entries: [grandChildFolder], total: 1 }
        if (params?.parent_id === 'grand1') return { entries: [], total: 0 }
        return { entries: [rootFolder], total: 1 }
      }
    )
  })

  it('进入深层文件夹后自动展开祖先链并高亮当前节点', async () => {
    renderTree({ currentFolderId: 'grand1', currentPathIds: ['root1', 'child1', 'grand1'] })

    expect(await screen.findByText('Docs')).toBeInTheDocument()
    // 祖先 root1 / child1 自动展开, 当前节点 grand1 也随之展开
    expect(await screen.findByText('Sub')).toBeInTheDocument()
    expect(await screen.findByText('Deep')).toBeInTheDocument()
    expect(mocks.listEntries).toHaveBeenCalledWith({ parent_id: 'root1' })
    expect(mocks.listEntries).toHaveBeenCalledWith({ parent_id: 'child1' })
  })

  it('点击树节点时回传完整祖先链, 供上层还原路径', async () => {
    const { onSelectFolder } = renderTree({
      currentFolderId: 'grand1',
      currentPathIds: ['root1', 'child1', 'grand1'],
    })

    fireEvent.click(await screen.findByText('Deep'))

    expect(onSelectFolder).toHaveBeenCalledWith(grandChildFolder, [rootFolder, childFolder])
  })

  it('切回上层再进入其他目录时, 之前进入过的分支自动合上', async () => {
    const { rerender } = renderTree({
      currentFolderId: 'grand1',
      currentPathIds: ['root1', 'child1', 'grand1'],
    })
    expect(await screen.findByText('Deep')).toBeInTheDocument()

    // 回到根目录: 路径清空, 自动展开的分支全部合上
    rerender({ currentFolderId: null, currentPathIds: [] })

    await waitFor(() => expect(screen.queryByText('Deep')).toBeNull())
    expect(screen.queryByText('Sub')).toBeNull()
    expect(screen.getByText('Docs')).toBeInTheDocument()
  })

  it('未进入文件夹时不展开任何子目录', async () => {
    renderTree({ currentFolderId: null, currentPathIds: [] })

    expect(await screen.findByText('Docs')).toBeInTheDocument()
    expect(screen.queryByText('Sub')).toBeNull()
    expect(mocks.listEntries).not.toHaveBeenCalledWith({ parent_id: 'root1' })
  })
})
