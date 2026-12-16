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
import { render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { MyServices } from './my-services'

const mocks = vi.hoisted(() => ({
  can: vi.fn<(code: string) => boolean>(() => true),
  listMcp: vi.fn(),
  listA2a: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: mocks.can }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: false }),
}))

vi.mock('@/components/ui/sidebar', () => ({
  SidebarTrigger: () => null,
  HEADER_SIDEBAR_TRIGGER_CLASS: '',
}))

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}))

vi.mock('@/lib/api', () => ({
  userServiceApi: {
    listMCPServers: mocks.listMcp,
    listA2AServers: mocks.listA2a,
    updateMCPServer: vi.fn(),
    createMCPServer: vi.fn(),
    setMCPServerEnabled: vi.fn(),
    deleteMCPServer: vi.fn(),
    updateA2AServer: vi.fn(),
    createA2AServer: vi.fn(),
    setA2AServerEnabled: vi.fn(),
    deleteA2AServer: vi.fn(),
  },
}))

/** 渲染我的服务页 */
function renderServices() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <MyServices />
    </I18nProvider>,
  )
}

describe('MyServices 权限门控', () => {
  beforeEach(() => {
    mocks.can.mockReset()
    mocks.listMcp.mockReset()
    mocks.listA2a.mockReset()
    mocks.listMcp.mockResolvedValue({ mcp_servers: [] })
    mocks.listA2a.mockResolvedValue({ a2a_servers: [] })
  })

  it('无 MCP/A2A 读码时不请求并提示无权限', () => {
    mocks.can.mockReturnValue(false)
    renderServices()

    expect(screen.getByText('暂无访问该页面的权限。')).toBeInTheDocument()
    expect(mocks.listMcp).not.toHaveBeenCalled()
    expect(mocks.listA2a).not.toHaveBeenCalled()
  })

  it('仅有 MCP 读码时只加载 MCP 并按只读展示', async () => {
    mocks.can.mockImplementation((code: string) => code === 'asset.mcp.read')
    renderServices()

    await waitFor(() => expect(mocks.listMcp).toHaveBeenCalledTimes(1))
    expect(mocks.listA2a).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: /MCP 服务/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /A2A 服务/ })).toBeNull()
    expect(screen.queryByRole('button', { name: '新增MCP' })).toBeNull()
    expect(screen.getByText('只读模式：可查看内容，不可进行修改操作。')).toBeInTheDocument()
  })

  it('MCP 读写码齐备时展示新增入口', async () => {
    mocks.can.mockImplementation(
      (code: string) => code === 'asset.mcp.read' || code === 'asset.mcp.write'
    )
    renderServices()

    await waitFor(() => expect(mocks.listMcp).toHaveBeenCalledTimes(1))
    expect(screen.getByRole('button', { name: '新增MCP' })).toBeInTheDocument()
    expect(screen.queryByText('只读模式：可查看内容，不可进行修改操作。')).toBeNull()
  })
})
