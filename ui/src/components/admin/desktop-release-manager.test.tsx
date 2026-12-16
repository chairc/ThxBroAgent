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
import { render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { DesktopReleaseManager } from './desktop-release-manager'

const auth = vi.hoisted(() => ({ can: vi.fn(() => true) }))

const mocks = vi.hoisted(() => ({
  listDesktopReleases: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))
vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: auth.can }),
}))
vi.mock('@/lib/api', () => ({
  adminApi: { listDesktopReleases: mocks.listDesktopReleases },
}))
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

function renderPanel() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <DesktopReleaseManager />
    </I18nProvider>,
  )
}

describe('DesktopReleaseManager', () => {
  beforeEach(() => {
    auth.can.mockReset()
    auth.can.mockReturnValue(true)
    mocks.listDesktopReleases.mockReset()
    mocks.listDesktopReleases.mockResolvedValue({ releases: [] })
  })

  it('缺少 admin.releases.read 时提示无权限且不请求发布记录', async () => {
    auth.can.mockImplementation(
      (code: string) => code === 'page.admin.releases' || code === 'admin.settings.read',
    )
    renderPanel()

    expect(await screen.findByText('您没有查看桌面端发布记录的权限。')).toBeInTheDocument()
    expect(mocks.listDesktopReleases).not.toHaveBeenCalled()
  })

  it('仅有 admin.releases.read 时只读展示且隐藏发布入口', async () => {
    auth.can.mockImplementation((code: string) => code === 'admin.releases.read')
    renderPanel()

    expect(await screen.findByText('只读模式：可查看发布记录，无发布或删除权限。')).toBeInTheDocument()
    expect(mocks.listDesktopReleases).toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: '发布版本' })).toBeNull()
  })
})
