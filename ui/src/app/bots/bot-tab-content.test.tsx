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
import type { AdminBot } from '@/lib/api/bots'
import { BotGroupTabContent, BotInboundTabContent } from './bot-tab-content'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/components/bots/bot-inbound-panel', () => ({
  BotInboundPanel: () => <div>inbound-panel</div>,
}))

/** 构造 Bot 目录项 */
function makeBot(overrides: Partial<AdminBot>): AdminBot {
  return {
    id: 'bot-1',
    slug: 'alpha',
    name: 'Alpha',
    description: '描述',
    avatar_url: null,
    owner_user_id: null,
    transport: 'http',
    a2a_server_id: null,
    visibility: 'public',
    status: 'active',
    active_version_id: 'ver-1',
    capabilities: {},
    metadata: {},
    version_no: 1,
    version_status: 'published',
    created_at: null,
    updated_at: null,
    can_manage: true,
    can_admin_operate: true,
    ...overrides,
  }
}

const usableBot = makeBot({ id: 'bot-1', slug: 'alpha', name: 'Alpha' })
const draftBot = makeBot({
  id: 'bot-2',
  slug: 'beta',
  name: 'Beta',
  status: 'draft',
  version_status: null,
})

type GroupProps = Parameters<typeof BotGroupTabContent>[0]

/** 渲染群聊标签页内容 */
function renderGroup(overrides: Partial<GroupProps> = {}) {
  const props: GroupProps = {
    bots: [],
    loading: false,
    disabled: false,
    canWrite: true,
    selected: [],
    coordinator: null,
    motionEnabled: false,
    guideVisible: false,
    onDismissGuide: vi.fn(),
    onToggle: vi.fn(),
    ...overrides,
  }
  return {
    props,
    ...render(
      <I18nProvider initialLocale="zh-CN">
        <BotGroupTabContent {...props} />
      </I18nProvider>,
    ),
  }
}

describe('BotGroupTabContent', () => {
  it('未启用时仅展示未启用提示', () => {
    renderGroup({ disabled: true, loading: true })
    expect(screen.getByText('Bot 群聊未启用。请联系管理员开启 Bot 运行时开关后重试。')).toBeInTheDocument()
    expect(screen.queryByText('加载中...')).toBeNull()
  })

  it('加载中展示加载态，空列表展示空态并带动效类名', () => {
    const { rerender } = renderGroup({ loading: true })
    expect(screen.getByText('加载中...')).toBeInTheDocument()

    rerender(
      <I18nProvider initialLocale="zh-CN">
        <BotGroupTabContent
          bots={[]}
          loading={false}
          disabled={false}
          canWrite={true}
          selected={[]}
          coordinator={null}
          motionEnabled={true}
          guideVisible={false}
          onDismissGuide={vi.fn()}
          onToggle={vi.fn()}
        />
      </I18nProvider>,
    )
    const empty = screen.getByText('暂无可用 Bot。请先在 Bot 管理中创建并发布 Bot 版本。')
    expect(empty.className).toContain('motion-fade-up')
  })

  it('按可用性禁用卡片并回传勾选事件，展示协调者徽标', () => {
    const { props } = renderGroup({
      bots: [usableBot, draftBot],
      selected: ['bot-1'],
      coordinator: 'bot-1',
    })
    expect(screen.getByText('可用 1 / 2')).toBeInTheDocument()
    expect(screen.getByText('协调者')).toBeInTheDocument()

    const usableButton = screen.getByRole('button', { name: /Alpha/ })
    expect(usableButton).toBeEnabled()
    fireEvent.click(usableButton)
    expect(props.onToggle).toHaveBeenCalledWith('bot-1')

    expect(screen.getByRole('button', { name: /Beta/ })).toBeDisabled()
  })

  it('无写码时禁用全部卡片', () => {
    renderGroup({ bots: [usableBot, draftBot], canWrite: false })
    expect(screen.getByRole('button', { name: /Alpha/ })).toBeDisabled()
    expect(screen.getByRole('button', { name: /Beta/ })).toBeDisabled()
  })

  it('点击引导关闭按钮触发回调', () => {
    const { props } = renderGroup({ guideVisible: true })
    expect(screen.getByText('Bot 能力速览')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '不再显示' }))
    expect(props.onDismissGuide).toHaveBeenCalledTimes(1)
  })
})

describe('BotInboundTabContent', () => {
  /** 渲染入站标签页内容 */
  function renderInbound(overrides: Partial<Parameters<typeof BotInboundTabContent>[0]> = {}) {
    return render(
      <I18nProvider initialLocale="zh-CN">
        <BotInboundTabContent
          bots={[]}
          loading={false}
          disabled={false}
          canWrite={true}
          {...overrides}
        />
      </I18nProvider>,
    )
  }

  it('未启用时展示未启用提示', () => {
    renderInbound({ disabled: true })
    expect(screen.getByText('Bot 能力未启用。请联系管理员开启 Bot 注册表与运行时开关后重试。')).toBeInTheDocument()
  })

  it('有 Bot 时渲染入站面板，空列表展示空态', () => {
    const { rerender } = renderInbound({ bots: [usableBot] })
    expect(screen.getByText('inbound-panel')).toBeInTheDocument()

    rerender(
      <I18nProvider initialLocale="zh-CN">
        <BotInboundTabContent bots={[]} loading={false} disabled={false} canWrite={true} />
      </I18nProvider>,
    )
    expect(screen.getByText('暂无可用 Bot。请先在 Bot 管理中创建并发布 Bot 版本。')).toBeInTheDocument()
  })
})
