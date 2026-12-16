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
import BotGroupPage from './page'

const mocks = vi.hoisted(() => ({
  can: vi.fn<(code: string) => boolean>(() => true),
  listBots: vi.fn(),
  createGroup: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: mocks.can }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: false }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => ({ discovery_guide: false }),
}))

vi.mock('@/hooks/use-hydrated', () => ({
  useHydrated: () => true,
}))

vi.mock('@/components/ui/sidebar', () => ({
  SidebarTrigger: () => null,
  HEADER_SIDEBAR_TRIGGER_CLASS: '',
}))

vi.mock('@/components/bots/bot-inbound-panel', () => ({
  BotInboundPanel: () => <div>inbound-panel</div>,
}))

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}))

vi.mock('@/lib/api/bots', () => ({
  botApi: { listBots: mocks.listBots },
  botGroupApi: { createGroup: mocks.createGroup },
  buildBotInboundBaseUrl: () => '',
}))

/** 渲染 Bot 群聊页 */
function renderPage() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <BotGroupPage />
    </I18nProvider>,
  )
}

describe('BotGroupPage 权限门控', () => {
  beforeEach(() => {
    mocks.can.mockReset()
    mocks.listBots.mockReset()
    mocks.listBots.mockResolvedValue({ bots: [] })
  })

  it('无 Bot 读码时不请求并提示无权限', () => {
    mocks.can.mockReturnValue(false)
    renderPage()

    expect(screen.getByText('暂无访问该页面的权限。')).toBeInTheDocument()
    expect(mocks.listBots).not.toHaveBeenCalled()
  })

  it('仅有读码时只读展示并隐藏创建群聊入口', async () => {
    mocks.can.mockImplementation((code: string) => code === 'asset.bot.read')
    renderPage()

    await waitFor(() => expect(mocks.listBots).toHaveBeenCalledTimes(1))
    expect(screen.getByText('只读模式：可查看内容，不可进行修改操作。')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /创建群聊/ })).toBeNull()
  })

  it('读写码齐备时展示创建群聊入口', async () => {
    mocks.can.mockReturnValue(true)
    renderPage()

    await waitFor(() => expect(mocks.listBots).toHaveBeenCalledTimes(1))
    expect(screen.getByRole('button', { name: /创建群聊/ })).toBeInTheDocument()
  })
})
