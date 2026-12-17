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

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { UserServiceUsage } from './user-service-usage'

const mocks = vi.hoisted(() => ({
  motionEnabled: true,
  canRead: true,
  canWrite: true,
  listUserServiceUsage: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    can: (code: string) => (
      code === 'admin.server.overview.read'
        ? mocks.canRead
        : code.startsWith('admin.') && code.endsWith('.write')
          ? mocks.canWrite
          : true
    ),
  }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: mocks.motionEnabled }),
}))

vi.mock('@/lib/api', () => ({
  adminApi: {
    listUserServiceUsage: mocks.listUserServiceUsage,
  },
}))

vi.mock('@/hooks/use-refresh', () => ({
  useRefresh: () => ({ refreshing: false, refresh: vi.fn() }),
}))

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))
vi.mock('./transfer-ownership-dialog', () => ({ TransferOwnershipDialog: () => null }))

const USAGE_ITEM = {
  kind: 'mcp',
  resource_id: 'mcp-1',
  display_name: 'demo-mcp',
  auth_scheme: 'none',
  enabled: true,
  owner_user_id: 'user-1',
  owner_username: 'alice',
  base_url: 'https://example.com',
  health_state: 'ok',
  calls_total: 1,
  calls_failed: 0,
  success_rate: 1,
  last_ok_at: null,
  last_failure_at: null,
  last_failure_message: null,
}

/** 记录 animate 调用 */
function stubAnimate() {
  const animate = vi.fn((...args: unknown[]) => {
    void args
    return { cancel: vi.fn() } as unknown as Animation
  })
  Object.defineProperty(Element.prototype, 'animate', {
    value: animate,
    configurable: true,
    writable: true,
  })
  return animate
}

function renderUsage() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <UserServiceUsage />
    </I18nProvider>,
  )
}

beforeEach(() => {
  mocks.motionEnabled = true
  mocks.canRead = true
  mocks.canWrite = true
  mocks.listUserServiceUsage.mockReset().mockResolvedValue({
    items: [USAGE_ITEM],
    pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
  })
})

afterEach(() => {
  Reflect.deleteProperty(Element.prototype, 'animate')
})

describe('UserServiceUsage', () => {
  it('动效开启时切换 MCP / A2A 播放内容入场并带列表动效类', async () => {
    const animate = stubAnimate()
    const { container } = renderUsage()

    expect(await screen.findByText('demo-mcp')).toBeInTheDocument()
    expect(container.querySelector('.motion-fade-up')).not.toBeNull()
    expect(container.querySelector('.motion-list-item')).not.toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'A2A 服务' }))

    expect(animate).toHaveBeenCalledTimes(1)
    expect(animate.mock.calls[0][0]).toEqual([
      { opacity: 0, transform: 'translateY(6px) scale(0.995)' },
      { opacity: 1, transform: 'translateY(0) scale(1)' },
    ])
  })

  it('动效关闭时切换 MCP / A2A 无动画且无列表动效类', async () => {
    mocks.motionEnabled = false
    const animate = stubAnimate()
    const { container } = renderUsage()

    expect(await screen.findByText('demo-mcp')).toBeInTheDocument()
    expect(container.querySelector('.motion-fade-up, .motion-list-item')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'A2A 服务' }))

    expect(animate).not.toHaveBeenCalled()
  })
})
