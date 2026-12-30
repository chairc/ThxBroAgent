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

import type { ReactNode } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import type { BotInboundClient, BotInboundClientIssued } from '@/lib/api/bots'
import {
  BotInboundClientsView,
  BotInboundEndpointsSection,
  BotInboundExamplesSection,
  BotInboundIssuedSecret,
  buildInboundEndpointUrls,
  formatInboundTime,
} from './bot-inbound-sections'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn(), replace: vi.fn() }),
}))

/** I18n Provider 包装 */
function renderWithI18n(ui: ReactNode) {
  return render(<I18nProvider initialLocale="zh-CN">{ui}</I18nProvider>)
}

/** 构造入站凭证测试数据 */
function makeClient(overrides: Partial<BotInboundClient> = {}): BotInboundClient {
  return {
    id: 'client-1',
    bot_id: 'bot-1',
    name: 'primary',
    scheme: 'bearer',
    key_id: 'kid-1',
    status: 'active',
    created_by: 'user-1',
    created_at: '2026-01-02T03:04:05Z',
    revoked_at: null,
    last_used_at: null,
    ...overrides,
  }
}

describe('buildInboundEndpointUrls', () => {
  it('按站点源与 slug 派生三个入站地址', () => {
    expect(buildInboundEndpointUrls('https://example.com', 'alpha')).toEqual({
      cardUrl: 'https://example.com/api/a2a/bots/alpha/.well-known/agent-card.json',
      sendUrl: 'https://example.com/api/a2a/bots/alpha/message/send',
      getUrl: 'https://example.com/api/a2a/bots/alpha/tasks/get',
    })
  })

  it('站点源为空或未选中 Bot 时返回空地址', () => {
    const empty = { cardUrl: '', sendUrl: '', getUrl: '' }
    expect(buildInboundEndpointUrls('', 'alpha')).toEqual(empty)
    expect(buildInboundEndpointUrls('https://example.com', null)).toEqual(empty)
  })
})

describe('formatInboundTime', () => {
  it('空值返回破折号，非法时间原样返回，合法时间本地化展示', () => {
    expect(formatInboundTime(null)).toBe('—')
    expect(formatInboundTime('not-a-date')).toBe('not-a-date')
    const iso = '2026-01-02T03:04:05Z'
    expect(formatInboundTime(iso)).toBe(new Date(iso).toLocaleString())
  })
})

describe('BotInboundEndpointsSection', () => {
  it('展示地址与占位，空地址禁用复制并标注不可用', () => {
    const onCopy = vi.fn()
    renderWithI18n(
      <BotInboundEndpointsSection
        cardUrl="https://example.com/card"
        sendUrl="https://example.com/send"
        getUrl=""
        onCopy={onCopy}
      />,
    )

    expect(screen.getByText('对外地址')).toBeInTheDocument()
    expect(screen.getByText('Agent Card')).toBeInTheDocument()
    expect(screen.getByText('提交任务')).toBeInTheDocument()
    expect(screen.getByText('轮询任务')).toBeInTheDocument()
    expect(screen.getByText('https://example.com/card')).toBeInTheDocument()
    expect(screen.getByText('https://example.com/send')).toBeInTheDocument()
    expect(screen.getByText('…')).toBeInTheDocument()

    const copyButtons = screen.getAllByTitle('复制地址')
    expect(copyButtons).toHaveLength(2)
    expect(screen.getByTitle('地址不可用')).toBeDisabled()

    fireEvent.click(copyButtons[0])
    expect(onCopy).toHaveBeenCalledWith('https://example.com/card')
    fireEvent.click(screen.getByTitle('地址不可用'))
    expect(onCopy).toHaveBeenCalledTimes(1)
  })
})

describe('BotInboundIssuedSecret', () => {
  const issued: BotInboundClientIssued = {
    ...makeClient(),
    secret: 'kid-1.secret-value',
  }

  it('无写权限或未下发凭证时不渲染', () => {
    const first = renderWithI18n(
      <BotInboundIssuedSecret canWrite={false} issued={issued} onCopy={vi.fn()} />,
    )
    expect(first.container).toBeEmptyDOMElement()
    first.unmount()

    const second = renderWithI18n(
      <BotInboundIssuedSecret canWrite issued={null} onCopy={vi.fn()} />,
    )
    expect(second.container).toBeEmptyDOMElement()
  })

  it('展示一次性明文与提示，复制转发明文', () => {
    const onCopy = vi.fn()
    renderWithI18n(<BotInboundIssuedSecret canWrite issued={issued} onCopy={onCopy} />)

    expect(screen.getByText('凭证已下发，只显示这一次')).toBeInTheDocument()
    expect(screen.getByText('kid-1.secret-value')).toBeInTheDocument()
    expect(
      screen.getByText('关闭提示后无法再次查看；丢失请吊销后重新下发。'),
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '复制' }))
    expect(onCopy).toHaveBeenCalledWith('kid-1.secret-value')
  })
})

describe('BotInboundClientsView', () => {
  it('按加载、失败、空列表顺序分派状态', () => {
    const loading = renderWithI18n(
      <BotInboundClientsView
        refreshing={false}
        loading
        loadError={null}
        clients={[]}
        canWrite
        onRevoke={vi.fn()}
      />,
    )
    expect(screen.getByText('加载凭证中...')).toBeInTheDocument()
    loading.unmount()

    const failed = renderWithI18n(
      <BotInboundClientsView
        refreshing={false}
        loading={false}
        loadError="boom"
        clients={[]}
        canWrite
        onRevoke={vi.fn()}
      />,
    )
    expect(screen.getByText('凭证加载失败：boom')).toBeInTheDocument()
    failed.unmount()

    renderWithI18n(
      <BotInboundClientsView
        refreshing={false}
        loading={false}
        loadError={null}
        clients={[]}
        canWrite
        onRevoke={vi.fn()}
      />,
    )
    expect(screen.getByText(/尚未下发凭证/)).toBeInTheDocument()
  })

  it('列表展示状态、类型、名称与时间，仅有效且可写时提供吊销', () => {
    const active = makeClient()
    const revoked = makeClient({
      id: 'client-2',
      name: '',
      scheme: 'hmac',
      status: 'revoked',
      key_id: 'kid-2',
      last_used_at: 'not-a-date',
      created_at: null,
    })
    const unknown = makeClient({
      id: 'client-3',
      name: 'weird',
      scheme: 'custom',
      status: 'revoked',
      key_id: 'kid-3',
    })
    const onRevoke = vi.fn()
    renderWithI18n(
      <BotInboundClientsView
        refreshing={false}
        loading={false}
        loadError={null}
        clients={[active, revoked, unknown]}
        canWrite
        onRevoke={onRevoke}
      />,
    )

    expect(screen.getByText('有效')).toBeInTheDocument()
    expect(screen.getAllByText('已吊销')).toHaveLength(2)
    expect(screen.getByText('Bearer')).toBeInTheDocument()
    expect(screen.getByText('HMAC')).toBeInTheDocument()
    expect(screen.getByText('custom')).toBeInTheDocument()
    expect(screen.getByText('primary')).toBeInTheDocument()
    expect(screen.getByText('未命名')).toBeInTheDocument()
    expect(screen.getByText(/kid-1/)).toBeInTheDocument()
    expect(screen.getAllByText('最近使用：—')).toHaveLength(2)
    expect(screen.getByText('最近使用：not-a-date')).toBeInTheDocument()
    expect(screen.getByText('创建：—')).toBeInTheDocument()

    const revokeButtons = screen.getAllByRole('button', { name: '吊销' })
    expect(revokeButtons).toHaveLength(1)
    fireEvent.click(revokeButtons[0])
    expect(onRevoke).toHaveBeenCalledWith(active)
  })

  it('无写权限时不提供吊销入口', () => {
    renderWithI18n(
      <BotInboundClientsView
        refreshing={false}
        loading={false}
        loadError={null}
        clients={[makeClient()]}
        canWrite={false}
        onRevoke={vi.fn()}
      />,
    )

    expect(screen.queryByRole('button', { name: '吊销' })).toBeNull()
  })

  it('仅在存在凭证时标记刷新中', () => {
    const withClients = renderWithI18n(
      <BotInboundClientsView
        refreshing
        loading={false}
        loadError={null}
        clients={[makeClient()]}
        canWrite
        onRevoke={vi.fn()}
      />,
    )
    expect(withClients.container.querySelector('[aria-busy="true"]')).not.toBeNull()
    withClients.unmount()

    const withoutClients = renderWithI18n(
      <BotInboundClientsView
        refreshing
        loading={false}
        loadError={null}
        clients={[]}
        canWrite
        onRevoke={vi.fn()}
      />,
    )
    expect(withoutClients.container.querySelector('[aria-busy="true"]')).toBeNull()
  })
})

describe('BotInboundExamplesSection', () => {
  it('展示占位提示、提交与轮询示例', () => {
    renderWithI18n(
      <BotInboundExamplesSection
        tokenPlaceholder="<key_id>.<secret>"
        sendExample="curl send"
        pollExample="curl poll"
      />,
    )

    expect(screen.getByText('调用示例')).toBeInTheDocument()
    expect(screen.getByText(/<key_id>\.<secret>/)).toBeInTheDocument()
    expect(screen.getByText('轮询任务：')).toBeInTheDocument()
    expect(screen.getByText('curl send')).toBeInTheDocument()
    expect(screen.getByText('curl poll')).toBeInTheDocument()
  })
})
