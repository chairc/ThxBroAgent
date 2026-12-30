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
import { I18nProvider } from '@/i18n/provider'
import type { UserA2AServer, UserMCPServer } from '@/lib/api/types'
import { MyServicesListView } from './my-services-list'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: false }),
}))

const mcpServer: UserMCPServer = {
  server_name: 'demo-mcp',
  transport: 'sse',
  enabled: true,
  description: '',
  url: 'https://example.com/mcp',
  auth_scheme: 'static_headers',
  auth_configured: true,
  headers_masked: { Authorization: 'Bearer ****' },
  invoke_timeout: null,
  max_concurrency: null,
}

const a2aServer: UserA2AServer = {
  id: 'a2a-1',
  base_url: 'https://example.com/a2a',
  name: '',
  enabled: false,
  auth_scheme: 'bearer_token',
  auth_configured: false,
  auth_config_masked: {},
}

/** 构造列表区默认 props, 按用例覆盖 */
function buildProps(overrides: Partial<React.ComponentProps<typeof MyServicesListView>> = {}) {
  return {
    activeTab: 'mcp' as const,
    loading: false,
    refreshing: false,
    motionEnabled: false,
    mcpCount: 1,
    a2aCount: 0,
    visibleMcp: [mcpServer],
    visibleA2a: [] as UserA2AServer[],
    canWriteMcp: true,
    canWriteA2a: true,
    onToggleMcp: vi.fn(),
    onToggleA2a: vi.fn(),
    onEditMcp: vi.fn(),
    onEditA2a: vi.fn(),
    onDeleteMcp: vi.fn(),
    onDeleteA2a: vi.fn(),
    ...overrides,
  }
}

/** 在中文 locale 下渲染列表区 */
function wrap(props: React.ComponentProps<typeof MyServicesListView>) {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <MyServicesListView {...props} />
    </I18nProvider>,
  )
}

describe('MyServicesListView', () => {
  it('首次加载且没有数据时只显示加载文案', () => {
    wrap(buildProps({ loading: true, mcpCount: 0, visibleMcp: [] }))

    expect(screen.getByText('加载中...')).toBeInTheDocument()
    expect(screen.queryByText('还没有自建MCP服务,点击右上角新增')).toBeNull()
  })

  it('MCP 列表为空时显示空态提示', () => {
    wrap(buildProps({ mcpCount: 0, visibleMcp: [] }))

    expect(screen.getByText('还没有自建MCP服务,点击右上角新增')).toBeInTheDocument()
  })

  it('MCP 卡片在可写时展示启停、编辑与删除操作并回传对应服务', () => {
    const props = buildProps()
    const { container } = wrap(props)

    expect(screen.getByText('demo-mcp')).toBeInTheDocument()
    expect(screen.getByText('无描述')).toBeInTheDocument()
    expect(screen.getByText('https://example.com/mcp')).toBeInTheDocument()
    expect(screen.getByText('sse · 凭证已配置')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('switch'))
    expect(props.onToggleMcp).toHaveBeenCalledWith(mcpServer)

    const buttons = container.querySelectorAll('button')
    fireEvent.click(buttons[1])
    expect(props.onEditMcp).toHaveBeenCalledWith(mcpServer)
    fireEvent.click(buttons[2])
    expect(props.onDeleteMcp).toHaveBeenCalledWith(mcpServer)
  })

  it('MCP 卡片在只读时隐藏启停与操作按钮', () => {
    wrap(buildProps({ canWriteMcp: false }))

    expect(screen.queryByRole('switch')).toBeNull()
    expect(screen.queryAllByRole('button')).toHaveLength(0)
    expect(screen.getByText('demo-mcp')).toBeInTheDocument()
  })

  it('A2A 卡片缺省名称时回退服务 ID, 并按写权限门控操作', () => {
    const props = buildProps({
      activeTab: 'a2a',
      mcpCount: 0,
      a2aCount: 1,
      visibleMcp: [],
      visibleA2a: [a2aServer],
    })
    const { container } = wrap(props)

    expect(screen.getByText('a2a-1')).toBeInTheDocument()
    expect(screen.getByText('停用')).toBeInTheDocument()
    expect(screen.getByText('凭证未配置')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('switch'))
    expect(props.onToggleA2a).toHaveBeenCalledWith(a2aServer)

    const buttons = container.querySelectorAll('button')
    fireEvent.click(buttons[1])
    expect(props.onEditA2a).toHaveBeenCalledWith(a2aServer)
    fireEvent.click(buttons[2])
    expect(props.onDeleteA2a).toHaveBeenCalledWith(a2aServer)
  })

  it('A2A 列表为空时显示空态提示', () => {
    wrap(buildProps({
      activeTab: 'a2a',
      mcpCount: 0,
      a2aCount: 0,
      visibleMcp: [],
      visibleA2a: [],
    }))

    expect(
      screen.getByText('还没有自建A2A服务,点击右上角新增(必须配置出站鉴权)'),
    ).toBeInTheDocument()
  })
})
