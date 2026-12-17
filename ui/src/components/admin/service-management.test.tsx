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
import { ServiceManagement } from './service-management'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: () => true }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: false }),
}))

vi.mock('./mcp-management', () => ({ McpManagement: () => <span>mcp-panel</span> }))
vi.mock('./a2a-management', () => ({ A2aManagement: () => <span>a2a-panel</span> }))
vi.mock('./user-service-usage', () => ({ UserServiceUsage: () => <span>usage-panel</span> }))

function renderPanel() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <ServiceManagement
        mcpServers={[]}
        mcpLoading={false}
        refreshMCPServers={vi.fn()}
        a2aServers={[]}
        a2aLoading={false}
        refreshA2AServers={vi.fn()}
        canTransfer={false}
      />
    </I18nProvider>,
  )
}

describe('ServiceManagement 标签整页切换', () => {
  it('切换左侧标签仅渲染当前子视图，旧视图卸载', () => {
    renderPanel()
    expect(screen.getByText('mcp-panel')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'A2A 管理' }))
    expect(screen.queryByText('mcp-panel')).toBeNull()
    expect(screen.getByText('a2a-panel')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '服务使用情况' }))
    expect(screen.queryByText('a2a-panel')).toBeNull()
    expect(screen.getByText('usage-panel')).toBeInTheDocument()
  })
})
