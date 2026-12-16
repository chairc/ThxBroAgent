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
import { DriveManager } from './drive-manager'

const mocks = vi.hoisted(() => ({
  drive: {
    listEntries: vi.fn(),
    getUsage: vi.fn(),
    search: vi.fn(),
    createFolder: vi.fn(),
    createTextFile: vi.fn(),
    deleteEntry: vi.fn(),
    setFavorite: vi.fn(),
    createAttachment: vi.fn(),
    getContent: vi.fn(),
    getDownloadUrl: vi.fn(),
    getProxyDownloadUrl: vi.fn(),
    uploadFile: vi.fn(),
    listShares: vi.fn(),
    listShareLinks: vi.fn(),
    addShare: vi.fn(),
    removeShare: vi.fn(),
    createShareLink: vi.fn(),
    revokeShareLink: vi.fn(),
    grantAgentWrite: vi.fn(),
  },
  session: { getSessions: vi.fn() },
  toast: { success: vi.fn(), error: vi.fn() },
  auth: { can: vi.fn<(code: string) => boolean>(() => true) },
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: mocks.auth.can }),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/lib/api/drive', () => ({ driveApi: mocks.drive }))
vi.mock('@/lib/api/session', () => ({ sessionApi: mocks.session }))
vi.mock('sonner', () => ({ toast: mocks.toast }))

const fileEntry: DriveEntry = {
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

/** 渲染文件库面板 */
function renderManager() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <DriveManager shareLinkEnabled={false} />
    </I18nProvider>
  )
}

describe('DriveManager', () => {
  beforeEach(() => {
    Object.values(mocks.drive).forEach((fn) => fn.mockReset())
    mocks.toast.success.mockReset()
    mocks.toast.error.mockReset()
    mocks.auth.can.mockReset()
    mocks.auth.can.mockReturnValue(true)
    sessionStorage.clear()
    mocks.drive.listEntries.mockImplementation(
      async (params?: { parent_id?: string | null; filter?: string }) => {
        if (params?.parent_id || params?.filter === 'favorite') {
          return { entries: [], total: 0 }
        }
        return { entries: [fileEntry], total: 1 }
      }
    )
    mocks.drive.getUsage.mockResolvedValue({ used_bytes: 12, quota_bytes: 0, file_count: 1 })
    mocks.drive.deleteEntry.mockResolvedValue(null)
    mocks.drive.createFolder.mockResolvedValue({ entry_id: 'folder1' })
    mocks.drive.createAttachment.mockResolvedValue({
      file_id: 'snap1',
      filename: 'notes.md',
      extension: 'md',
      mime_type: 'text/markdown',
      size: 12,
    })
  })

  it('加载后展示根目录文件与配额', async () => {
    renderManager()

    expect(await screen.findByText('notes.md')).toBeInTheDocument()
    expect(await screen.findByText(/已用 12\.00 B \/ 不限/)).toBeInTheDocument()
  })

  it('列表请求失败时降级为空态', async () => {
    mocks.drive.listEntries.mockRejectedValue(new Error('boom'))
    renderManager()

    expect(await screen.findByText('暂无内容')).toBeInTheDocument()
  })

  it('新建文件夹提交到当前根目录', async () => {
    renderManager()
    await screen.findByText('notes.md')

    fireEvent.click(screen.getByRole('button', { name: '新建文件夹' }))
    fireEvent.change(await screen.findByLabelText('名称'), { target: { value: '资料' } })
    fireEvent.click(screen.getByRole('button', { name: '创建' }))

    await waitFor(() =>
      expect(mocks.drive.createFolder).toHaveBeenCalledWith({
        name: '资料',
        parent_id: null,
      })
    )
    expect(mocks.toast.success).toHaveBeenCalledWith('创建成功')
  })

  it('删除需二次确认后调用接口', async () => {
    renderManager()
    await screen.findByText('notes.md')

    fireEvent.click(screen.getByRole('button', { name: '删除' }))
    expect(await screen.findByText('确认删除“notes.md”？文件夹将连同内容一起删除。')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '确认删除' }))

    await waitFor(() => expect(mocks.drive.deleteEntry).toHaveBeenCalledWith('f1'))
    expect(mocks.toast.success).toHaveBeenCalledWith('已删除')
  })

  it('宽屏详情栏提供可拖拽分隔线并记住宽度', async () => {
    const originalWidth = window.innerWidth
    window.innerWidth = 1440
    mocks.drive.getContent.mockResolvedValue({
      entry_id: 'f1',
      text_content: '# 内容',
      char_count: 4,
      updated_at: '2026-01-01T00:00:00Z',
    })
    localStorage.clear()
    try {
      renderManager()
      await screen.findByText('notes.md')

      fireEvent.click(screen.getByText('notes.md'))
      const separator = await screen.findByRole('separator')

      fireEvent.pointerDown(separator, { pointerId: 1, clientX: 1000 })
      fireEvent.pointerMove(window, { clientX: 600 })
      fireEvent.pointerUp(window)

      // 宽度 = 视口宽 - 指针横坐标, 松手即持久化
      expect((separator.parentElement as HTMLElement).style.width).toBe('840px')
      expect(localStorage.getItem('drive-detail-panel-width')).toBe('840')
    } finally {
      window.innerWidth = originalWidth
    }
  })

  it('移动端点击文件打开预览面板并可返回列表', async () => {
    const originalWidth = window.innerWidth
    window.innerWidth = 375
    mocks.drive.getContent.mockResolvedValue({
      entry_id: 'f1',
      text_content: '# 内容',
      char_count: 4,
      updated_at: '2026-01-01T00:00:00Z',
    })
    try {
      renderManager()
      await screen.findByText('notes.md')

      fireEvent.click(screen.getByText('notes.md'))

      const back = await screen.findByRole('button', { name: '返回' })
      expect(back).toBeInTheDocument()
      // 窄屏为全屏覆盖层, 关闭后回到列表
      fireEvent.click(back)
      expect(screen.queryByRole('button', { name: '返回' })).toBeNull()
    } finally {
      window.innerWidth = originalWidth
    }
  })

  it('加入对话会缓存附件并广播事件', async () => {
    const listener = vi.fn()
    window.addEventListener('drive:attach', listener)
    renderManager()
    await screen.findByText('notes.md')

    fireEvent.click(screen.getByRole('button', { name: '加入对话' }))

    await waitFor(() => expect(mocks.drive.createAttachment).toHaveBeenCalledWith('f1'))
    await waitFor(() => expect(listener).toHaveBeenCalled())
    const pending = JSON.parse(sessionStorage.getItem('drive_pending_attachments') || '[]')
    expect(pending).toHaveLength(1)
    // 会话附件链路按 FileInfo 读取, 必须把 file_id 映射为 id
    expect(pending[0]).toMatchObject({ id: 'snap1', filename: 'notes.md', size: 12 })
    window.removeEventListener('drive:attach', listener)
  })

  it('无文件库读码时不请求并展示无权限提示', () => {
    mocks.auth.can.mockReturnValue(false)
    renderManager()

    expect(screen.getByText('暂无访问该页面的权限。')).toBeInTheDocument()
    expect(mocks.drive.listEntries).not.toHaveBeenCalled()
    expect(mocks.drive.getUsage).not.toHaveBeenCalled()
    expect(screen.queryByText('notes.md')).toBeNull()
  })

  it('仅有读码时只读展示并隐藏写入口', async () => {
    mocks.auth.can.mockImplementation((code: string) => code === 'asset.library.drive.read')
    renderManager()

    expect(await screen.findByText('notes.md')).toBeInTheDocument()
    expect(screen.getByText('只读模式：可查看内容，不可进行修改操作。')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '上传' })).toBeNull()
    expect(screen.queryByRole('button', { name: '新建文件夹' })).toBeNull()
    expect(screen.queryByRole('button', { name: '删除' })).toBeNull()
    expect(screen.getByRole('button', { name: '加入对话' })).toBeInTheDocument()
  })
})
