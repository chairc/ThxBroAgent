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
import { DriveQuotaAdmin } from './drive-quota-admin'

const mocks = vi.hoisted(() => {
  const allowed = new Set<string>()
  return {
    allowed,
    motionEnabled: false,
    can: vi.fn((code: string) => allowed.has(code)),
    listUserQuotas: vi.fn(),
    setUserQuota: vi.fn(),
    recomputeUserUsage: vi.fn(),
    getDefaultQuota: vi.fn(),
    setDefaultQuota: vi.fn(),
  }
})

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))
vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: mocks.can }),
}))
vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: mocks.motionEnabled }),
}))
vi.mock('@/lib/api/drive', () => ({
  driveApi: {
    listUserQuotas: mocks.listUserQuotas,
    setUserQuota: mocks.setUserQuota,
    recomputeUserUsage: mocks.recomputeUserUsage,
    getDefaultQuota: mocks.getDefaultQuota,
    setDefaultQuota: mocks.setDefaultQuota,
  },
}))
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

const QUOTA_USER = {
  user_id: 'u1',
  username: 'alice',
  phone: '',
  email: '',
  used_bytes: 1024,
  quota_bytes: 100,
  file_count: 2,
}

function renderPanel() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <DriveQuotaAdmin />
    </I18nProvider>,
  )
}

describe('DriveQuotaAdmin', () => {
  beforeEach(() => {
    mocks.allowed.clear()
    mocks.motionEnabled = false
    Object.values(mocks).forEach((value) => {
      if (typeof value === 'function' && 'mockReset' in value) value.mockReset()
    })
    mocks.listUserQuotas.mockResolvedValue({ users: [QUOTA_USER] })
    mocks.getDefaultQuota.mockResolvedValue({ quota_bytes: 500 })
    mocks.setUserQuota.mockResolvedValue({ user_id: 'u1', quota_bytes: 2048 })
    mocks.recomputeUserUsage.mockResolvedValue({ user_id: 'u1', used_bytes: 1024 })
    mocks.setDefaultQuota.mockResolvedValue({ quota_bytes: 999 })
  })

  it('仅有页面码时提示无查看权限且不请求配额数据', async () => {
    mocks.allowed.add('page.admin.drivequota')
    renderPanel()

    expect(await screen.findByText('您没有查看云盘配额的权限。')).toBeInTheDocument()
    expect(mocks.listUserQuotas).not.toHaveBeenCalled()
    expect(mocks.getDefaultQuota).not.toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: '保存' })).not.toBeInTheDocument()
  })

  it('仅有 admin.drive.read 时只读展示且隐藏写入口', async () => {
    mocks.allowed.add('page.admin.drivequota')
    mocks.allowed.add('admin.drive.read')
    renderPanel()

    expect(await screen.findByText('alice')).toBeInTheDocument()
    expect(screen.getByText('只读模式：可查看配额，无编辑权限。')).toBeInTheDocument()
    expect(screen.getByLabelText('默认配额（字节）')).toHaveValue(500)
    expect(screen.getByLabelText('默认配额（字节）')).toBeDisabled()
    expect(screen.getByText('100.00 B')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '保存' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '重算' })).not.toBeInTheDocument()
  })

  it('动效开启时列表容器与列表项带入场类', async () => {
    mocks.motionEnabled = true
    mocks.allowed.add('page.admin.drivequota')
    mocks.allowed.add('admin.drive.read')
    const { container } = renderPanel()

    expect(await screen.findByText('alice')).toBeInTheDocument()
    expect(container.querySelector('.motion-fade-up')).not.toBeNull()
    expect(container.querySelector('.motion-list-item')).not.toBeNull()
  })

  it('具备 admin.drive.read 与 admin.drive.write 时可保存与重算', async () => {
    mocks.allowed.add('page.admin.drivequota')
    mocks.allowed.add('admin.drive.read')
    mocks.allowed.add('admin.drive.write')
    renderPanel()

    expect(await screen.findByText('alice')).toBeInTheDocument()
    expect(screen.getByLabelText('默认配额（字节）')).toHaveValue(500)

    fireEvent.change(screen.getByLabelText('配额（字节）'), { target: { value: '2048' } })
    const saveButtons = screen.getAllByRole('button', { name: '保存' })
    expect(saveButtons).toHaveLength(2)
    fireEvent.click(saveButtons[1])

    await waitFor(() => expect(mocks.setUserQuota).toHaveBeenCalledWith('u1', 2048))

    fireEvent.click(screen.getByRole('button', { name: '重算' }))
    await waitFor(() => expect(mocks.recomputeUserUsage).toHaveBeenCalledWith('u1'))

    fireEvent.change(screen.getByLabelText('默认配额（字节）'), { target: { value: '999' } })
    fireEvent.click(screen.getAllByRole('button', { name: '保存' })[0])
    await waitFor(() => expect(mocks.setDefaultQuota).toHaveBeenCalledWith(999))
  })
})
