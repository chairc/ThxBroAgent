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
import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import { PanelProfile } from './panel-profile'
import { I18nProvider } from '@/i18n/provider'

const mocks = vi.hoisted(() => ({
  getLoginMethods: vi.fn(),
  listThirdPartyBindings: vi.fn(),
  getAccountDeletionImpact: vi.fn(),
  requestAccountDeletionChallenge: vi.fn(),
  requestAccountDeletion: vi.fn(),
  cancelAccountDeletion: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('next/link', () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    user: {
      user_id: 'u1',
      username: 'alice',
      phone: '',
      role: 'user',
      is_active: true,
      display_name: 'Alice',
      email: 'alice@example.com',
    },
    isAuthenticated: true,
    thirdPartyLogin: vi.fn(),
    logout: vi.fn(),
  }),
}))

vi.mock('@/lib/api', () => ({ authApi: mocks }))

/** 注销影响预览的资产影响面基线(无资产) */
const emptyAssets = {
  user_id: 'u1',
  exists: true,
  bots: { total: 0, private: 0, team: 0, public: 0, acl_shared: 0 },
  mcp_servers: 0,
  a2a_servers: 0,
  skills_personal: 0,
  inbound_clients: { total: 0, active_last_30d: 0, last_used_at_max: null },
  sessions_last_7d: 0,
  disposition: [],
}

/** 渲染个人主页面板(i18n 默认关闭 → legacy 中文) */
function renderProfile() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <PanelProfile onNavigate={() => {}} />
    </I18nProvider>,
  )
}

describe('PanelProfile 注销账号', () => {
  beforeEach(() => {
    mocks.getLoginMethods.mockReset()
    mocks.listThirdPartyBindings.mockReset()
    mocks.getAccountDeletionImpact.mockReset()
    mocks.getLoginMethods.mockResolvedValue({
      sso_enabled: true,
      phone_login_enabled: true,
      third_party_enabled: false,
      third_party: [],
    })
    mocks.listThirdPartyBindings.mockResolvedValue({ bindings: [] })
  })

  it('待注销状态展示到期时间与恢复入口', async () => {
    mocks.getAccountDeletionImpact.mockResolvedValue({
      user_id: 'u1',
      username: 'alice',
      display_name: 'Alice',
      role: 'user',
      is_pending_deletion: true,
      deletion_requested_at: '2026-01-01T00:00:00Z',
      deletion_due_at: '2026-01-31T00:00:00Z',
      grace_days: 30,
      verification_methods: ['password'],
      has_third_party_identity: false,
      assets: emptyAssets,
    })

    renderProfile()

    expect(await screen.findByText('账号已提交注销')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: '恢复账号' })).toHaveAttribute('href', '/recovery')
    expect(screen.queryByRole('button', { name: '注销我的账号' })).toBeNull()
  })

  it('未注销时展示恢复期、资产处置清单与注销入口', async () => {
    mocks.getAccountDeletionImpact.mockResolvedValue({
      user_id: 'u1',
      username: 'alice',
      display_name: 'Alice',
      role: 'user',
      is_pending_deletion: false,
      deletion_requested_at: null,
      deletion_due_at: null,
      grace_days: 30,
      verification_methods: ['password', 'email'],
      has_third_party_identity: true,
      assets: {
        ...emptyAssets,
        bots: { total: 2, private: 2, team: 0, public: 0, acl_shared: 0 },
        disposition: [
          {
            asset_type: 'bot',
            label: 'Bot',
            total: 2,
            action: 'archive_transfer',
            action_label: '归档并转交',
          },
        ],
      },
    })

    renderProfile()

    expect(await screen.findByText(/恢复期 30 天/)).toBeInTheDocument()
    expect(screen.getByText('归档并转交超级管理员')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '注销我的账号' })).toBeInTheDocument()
    expect(screen.getByRole('group', { name: '验证方式' })).toBeInTheDocument()
  })
})
