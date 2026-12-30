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
import type { ReactNode } from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import type { AccountDeletionPreview } from '@/lib/api/types'
import {
  ProfileAccountDeletionSection,
  type ProfileAccountDeletionSectionProps,
} from './profile-account-deletion'

vi.mock('next/link', () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

/** 构造注销影响预览默认值 */
function makeDeletion(overrides: Partial<AccountDeletionPreview> = {}): AccountDeletionPreview {
  return {
    user_id: 'u1',
    username: 'alice',
    display_name: 'Alice',
    role: 'user',
    is_pending_deletion: false,
    deletion_requested_at: null,
    deletion_due_at: null,
    grace_days: 30,
    verification_methods: ['password', 'email'],
    has_third_party_identity: false,
    assets: {
      user_id: 'u1',
      bots: { total: 0, private: 0, team: 0, public: 0, acl_shared: 0 },
      mcp_servers: 0,
      a2a_servers: 0,
      skills_personal: 0,
      inbound_clients: { total: 0, active_last_30d: 0, last_used_at_max: null },
      sessions_last_7d: 0,
      disposition: [],
    },
    ...overrides,
  }
}

/** 构造危险区默认属性 */
function makeProps(
  overrides: Partial<ProfileAccountDeletionSectionProps> = {}
): ProfileAccountDeletionSectionProps {
  return {
    deletionState: 'ready',
    deletion: makeDeletion(),
    method: 'password',
    onMethodChange: vi.fn(),
    password: '',
    onPasswordChange: vi.fn(),
    code: '',
    onCodeChange: vi.fn(),
    challengeId: '',
    cooldown: 0,
    requestingCode: false,
    onRequestCode: vi.fn(),
    deletingAccount: false,
    onRequestDeletion: vi.fn(),
    formatTime: (value) => (value ? `time:${value}` : 'empty-time'),
    ...overrides,
  }
}

/** 渲染注销危险区(固定中文文案) */
function renderSection(props: ProfileAccountDeletionSectionProps) {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <ProfileAccountDeletionSection {...props} />
    </I18nProvider>,
  )
}

describe('ProfileAccountDeletionSection', () => {
  it('加载中展示加载提示', () => {
    renderSection(makeProps({ deletionState: 'loading', deletion: null }))
    expect(screen.getByText('正在加载注销影响...')).toBeInTheDocument()
  })

  it('加载失败或缺少预览时展示失败提示', () => {
    renderSection(makeProps({ deletionState: 'error', deletion: null }))
    expect(screen.getByText('暂时无法获取注销信息')).toBeInTheDocument()
  })

  it('待注销状态展示到期时间与恢复入口', () => {
    renderSection(
      makeProps({
        deletion: makeDeletion({
          is_pending_deletion: true,
          deletion_requested_at: '2026-01-01T00:00:00Z',
          deletion_due_at: '2026-01-31T00:00:00Z',
        }),
      })
    )
    expect(screen.getByText('账号已提交注销')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: '恢复账号' })).toHaveAttribute('href', '/recovery')
    expect(screen.getByText('time:2026-01-31T00:00:00Z')).toBeInTheDocument()
  })

  it('可办理状态展示资产处置并响应密码输入与注销发起', () => {
    const props = makeProps({
      deletion: makeDeletion({
        has_third_party_identity: true,
        assets: {
          user_id: 'u1',
          bots: { total: 2, private: 2, team: 0, public: 0, acl_shared: 0 },
          mcp_servers: 0,
          a2a_servers: 0,
          skills_personal: 0,
          inbound_clients: { total: 0, active_last_30d: 0, last_used_at_max: null },
          sessions_last_7d: 0,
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
      }),
    })
    renderSection(props)

    expect(screen.getByText(/恢复期 30 天/)).toBeInTheDocument()
    expect(screen.getByText('归档并转交超级管理员')).toBeInTheDocument()
    expect(screen.getByText('已关联的第三方账号在注销后将无法登录。')).toBeInTheDocument()
    expect(screen.getByRole('group', { name: '验证方式' })).toBeInTheDocument()
    expect(screen.getByLabelText('当前密码')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('当前密码'), { target: { value: 'secret' } })
    expect(props.onPasswordChange).toHaveBeenCalledWith('secret')

    fireEvent.click(screen.getByRole('button', { name: '注销我的账号' }))
    expect(props.onRequestDeletion).toHaveBeenCalledTimes(1)
  })

  it('邮箱验证码模式按冷却与挑战状态禁用控件并过滤非数字输入', () => {
    const props = makeProps({
      method: 'email',
      challengeId: 'c1',
      cooldown: 12,
      code: '',
    })
    renderSection(props)

    fireEvent.click(screen.getByRole('radio', { name: '使用当前密码验证' }))
    expect(props.onMethodChange).toHaveBeenCalledWith('password')

    const sendButton = screen.getByRole('button', { name: '12 秒后可重新发送' })
    expect(sendButton).toBeDisabled()

    const codeInput = screen.getByLabelText('验证码')
    expect(codeInput).toBeEnabled()
    fireEvent.change(codeInput, { target: { value: 'a1b2-34567890' } })
    expect(props.onCodeChange).toHaveBeenCalledWith('12345678')
  })
})
