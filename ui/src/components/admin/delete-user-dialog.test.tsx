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
import type { AdminAssetImpact, AdminUser } from '@/lib/api/types'
import { DeleteUserDialog } from './delete-user-dialog'

const api = vi.hoisted(() => ({
  getUserAssetImpact: vi.fn(),
  deleteUser: vi.fn(),
}))

const toastMock = vi.hoisted(() => ({
  success: vi.fn(),
  error: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
  usePathname: () => '/admin',
  useSearchParams: () => new URLSearchParams(),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: false }),
}))

vi.mock('sonner', () => ({ toast: toastMock }))

vi.mock('@/lib/api', () => ({ adminApi: api }))

const target: AdminUser = {
  user_id: 'u1',
  username: 'alice',
  phone: '',
  role: 'user',
  is_active: true,
}

const impactWithAssets: AdminAssetImpact = {
  user_id: 'u1',
  bots: { total: 2, private: 1, team: 0, public: 1, acl_shared: 0 },
  mcp_servers: 0,
  a2a_servers: 0,
  skills_personal: 0,
  inbound_clients: { total: 3, active_last_30d: 3, last_used_at_max: null },
  sessions_last_7d: 0,
  disposition: [
    {
      asset_type: 'bot',
      label: 'Bot',
      total: 2,
      action: 'archive_transfer',
      action_label: '归档并转交',
      detail: null,
    },
  ],
}

const emptyImpact: AdminAssetImpact = {
  user_id: 'u1',
  bots: { total: 0, private: 0, team: 0, public: 0, acl_shared: 0 },
  mcp_servers: 0,
  a2a_servers: 0,
  skills_personal: 0,
  inbound_clients: { total: 0, active_last_30d: 0, last_used_at_max: null },
  sessions_last_7d: 0,
  disposition: [],
}

const deleteResult = {
  bots_archived_transferred: 2,
  mcp_servers_disabled_transferred: 0,
  a2a_servers_disabled_transferred: 0,
  skills_archived: 0,
  inbound_clients_revoked: 0,
}

function renderDialog(handlers?: { onClose?: () => void; onDeleted?: () => void }) {
  const onClose = handlers?.onClose ?? vi.fn()
  const onDeleted = handlers?.onDeleted ?? vi.fn()
  render(
    <I18nProvider initialLocale="zh-CN">
      <DeleteUserDialog user={target} onClose={onClose} onDeleted={onDeleted} />
    </I18nProvider>,
  )
  return { onClose, onDeleted }
}

describe('DeleteUserDialog 资产影响面与删除流程', () => {
  beforeEach(() => {
    api.getUserAssetImpact.mockReset()
    api.deleteUser.mockReset()
    toastMock.success.mockReset()
    toastMock.error.mockReset()
    api.getUserAssetImpact.mockResolvedValue(impactWithAssets)
    api.deleteUser.mockResolvedValue(deleteResult)
  })

  it('预检影响面后展示处置清单与放行选项，归档勾选隐藏放行位并提交对应载荷', async () => {
    const { onClose, onDeleted } = renderDialog()

    expect(await screen.findByText('资产将按下列方式处置（归档/停用/吊销，不物理删除数据）：')).toBeTruthy()
    expect(screen.getByText(/放行公开 Bot（1 个）/)).toBeTruthy()
    expect(screen.getByText(/吊销近30天活跃入站凭证（3 个）/)).toBeTruthy()

    // 勾选归档并转交后隐藏公开 Bot 与入站凭证放行位
    fireEvent.click(screen.getByLabelText(/归档并转交全部资产/))
    expect(screen.queryByText(/放行公开 Bot/)).toBeNull()
    expect(screen.queryByText(/吊销近30天活跃入站凭证/)).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: '确认删除' }))
    await waitFor(() => expect(api.deleteUser).toHaveBeenCalledWith('u1', {
      confirmUserId: 'u1',
      archiveAssets: true,
      forcePublic: false,
      revokeInbound: false,
    }))
    await waitFor(() => expect(onDeleted).toHaveBeenCalledTimes(1))
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(toastMock.success).toHaveBeenCalledWith('删除成功，已处置：Bot 2 个已归档转交')
  })

  it('未勾选归档时原样传递放行位', async () => {
    const { onDeleted } = renderDialog()

    expect(await screen.findByText(/放行公开 Bot（1 个）/)).toBeTruthy()
    fireEvent.click(screen.getByLabelText(/放行公开 Bot/))
    fireEvent.click(screen.getByLabelText(/吊销近30天活跃入站凭证/))
    fireEvent.click(screen.getByRole('button', { name: '确认删除' }))
    await waitFor(() => expect(api.deleteUser).toHaveBeenCalledWith('u1', {
      confirmUserId: 'u1',
      archiveAssets: false,
      forcePublic: true,
      revokeInbound: true,
    }))
    expect(onDeleted).toHaveBeenCalledTimes(1)
  })

  it('取消确认不发起删除请求并关闭弹窗', async () => {
    const { onClose, onDeleted } = renderDialog()

    expect(await screen.findByText('确定删除用户「alice」吗? 此操作不可撤销。')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '取消' }))
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(api.deleteUser).not.toHaveBeenCalled()
    expect(onDeleted).not.toHaveBeenCalled()
  })

  it('无自建资产时不渲染处置选项，确认后仅提交确认位', async () => {
    api.getUserAssetImpact.mockResolvedValue(emptyImpact)
    api.deleteUser.mockResolvedValue({
      bots_archived_transferred: 0,
      mcp_servers_disabled_transferred: 0,
      a2a_servers_disabled_transferred: 0,
      skills_archived: 0,
      inbound_clients_revoked: 0,
    })
    renderDialog()

    expect(await screen.findByText('确定删除用户「alice」吗? 此操作不可撤销。')).toBeTruthy()
    await waitFor(() => expect(api.getUserAssetImpact).toHaveBeenCalledWith('u1'))
    expect(screen.queryByLabelText(/归档并转交全部资产/)).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: '确认删除' }))
    await waitFor(() => expect(api.deleteUser).toHaveBeenCalledWith('u1', {
      confirmUserId: 'u1',
      archiveAssets: false,
      forcePublic: false,
      revokeInbound: false,
    }))
    expect(toastMock.success).toHaveBeenCalledWith('删除成功')
  })

  it('删除失败时提示后端错误信息并关闭弹窗', async () => {
    api.deleteUser.mockRejectedValue(new Error('目标用户存在未转移资产'))
    const { onClose, onDeleted } = renderDialog()

    expect(await screen.findByRole('button', { name: '确认删除' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '确认删除' }))
    await waitFor(() => expect(toastMock.error).toHaveBeenCalledWith('目标用户存在未转移资产'))
    expect(onDeleted).not.toHaveBeenCalled()
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})
