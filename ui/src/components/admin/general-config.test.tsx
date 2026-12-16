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
import { act, fireEvent, render, screen } from '@testing-library/react'
import { GeneralConfig } from './general-config'
import { I18nProvider } from '@/i18n/provider'

const auth = vi.hoisted(() => ({
  role: 'super_admin' as 'super_admin' | 'admin',
  can: vi.fn(() => true),
}))

const mocks = vi.hoisted(() => ({
  config: {
    getAgentConfig: vi.fn(),
    getAuthConfig: vi.fn(),
    getEmailConfig: vi.fn(),
    updateAuthConfig: vi.fn(),
  },
  settings: {
    getAdmin: vi.fn(),
    update: vi.fn(),
  },
  admin: {
    listIdentityProviders: vi.fn(),
  },
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ user: { role: auth.role }, can: auth.can }),
}))

vi.mock('@/providers/app-settings-provider', () => ({
  useAppSettings: () => ({ refresh: vi.fn() }),
}))

vi.mock('@/lib/api', () => ({
  configApi: mocks.config,
  systemSettingsApi: mocks.settings,
  adminApi: mocks.admin,
}))

/** 渲染登录配置页签并等待配置加载完成 */
async function renderAuthTab() {
  render(
    <I18nProvider initialLocale="zh-CN">
      <GeneralConfig />
    </I18nProvider>,
  )
  fireEvent.click(await screen.findByRole('button', { name: '登录配置' }))
  // 冲掉内嵌第三方平台列表的异步加载, 避免状态更新落在 act 之外
  await act(async () => {})
}

function renderConfig() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <GeneralConfig />
    </I18nProvider>,
  )
}

describe('GeneralConfig 登录配置', () => {
  beforeEach(() => {
    auth.role = 'super_admin'
    auth.can.mockReset()
    auth.can.mockReturnValue(true)
    mocks.config.getAgentConfig.mockReset()
    mocks.config.getAuthConfig.mockReset()
    mocks.config.getEmailConfig.mockReset()
    mocks.settings.getAdmin.mockReset()
    mocks.admin.listIdentityProviders.mockReset()
    mocks.config.getAgentConfig.mockResolvedValue({})
    mocks.config.getAuthConfig.mockResolvedValue({
      sso_enabled: true,
      phone_login_enabled: true,
      email_login_enabled: false,
      third_party_enabled: false,
      registration_enabled: false,
      email_registration_enabled: false,
      third_party_registration_enabled: false,
      third_party_contact_requirement: 'none',
    })
    mocks.config.getEmailConfig.mockResolvedValue({
      host: '',
      port: 587,
      username: '',
      sender: '',
      use_ssl: false,
      use_starttls: true,
      has_password: false,
    })
    mocks.settings.getAdmin.mockResolvedValue(null)
    mocks.admin.listIdentityProviders.mockResolvedValue({ providers: [], has_secret: false })
  })

  it('登录方式包含统一身份认证、手机号密码与邮箱登录', async () => {
    await renderAuthTab()

    expect(await screen.findByText('登录方式')).toBeInTheDocument()
    expect(screen.getByText('注册方式')).toBeInTheDocument()
    expect(screen.getByRole('switch', { name: '统一身份认证' })).toBeInTheDocument()
    expect(screen.getByRole('switch', { name: '手机号密码登录' })).toBeInTheDocument()
    expect(screen.getByRole('switch', { name: '邮箱登录' })).toBeInTheDocument()
    expect(screen.getByRole('switch', { name: '第三方账号登录' })).toBeInTheDocument()
    expect(screen.getByText('其他登录方式')).toBeInTheDocument()
    expect(await screen.findByText('第三方登录平台')).toBeInTheDocument()
    expect(await screen.findByText('暂未配置第三方登录平台')).toBeInTheDocument()
    expect(screen.getByRole('switch', { name: '开放注册' })).toBeInTheDocument()
    expect(screen.queryByRole('switch', { name: '验证码登录' })).toBeNull()
    expect(screen.queryByRole('switch', { name: '手机号验证码注册' })).toBeNull()
  })

  it('平台管理员仅有查看码时 Agent 配置只读', async () => {
    auth.role = 'admin'
    auth.can.mockImplementation((code: string) => code === 'admin.settings.read')
    renderConfig()

    expect(await screen.findByText('只读模式：可查看配置，无编辑权限。')).toBeInTheDocument()
    expect(mocks.config.getAgentConfig).toHaveBeenCalled()
    expect(mocks.config.getAuthConfig).not.toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: '保存配置' })).toBeNull()
  })

  it('仅有页面码时提示无权限且不请求配置', async () => {
    auth.role = 'admin'
    auth.can.mockReturnValue(false)
    renderConfig()

    expect(await screen.findByText('您没有查看或编辑通用配置的权限。')).toBeInTheDocument()
    expect(mocks.config.getAgentConfig).not.toHaveBeenCalled()
  })

  it('点击文字不会切换开关，仅点击开关本身生效', async () => {
    await renderAuthTab()
    // 等待内嵌的第三方平台列表加载完成, 避免异步状态更新落在 act 之外
    await screen.findByText('暂未配置第三方登录平台')

    const sso = await screen.findByRole('switch', { name: '统一身份认证' })
    expect(sso).toHaveAttribute('data-state', 'checked')

    fireEvent.click(screen.getByText('统一身份认证'))
    expect(sso).toHaveAttribute('data-state', 'checked')

    fireEvent.click(sso)
    expect(sso).toHaveAttribute('data-state', 'unchecked')

    const password = screen.getByRole('switch', { name: '手机号密码登录' })
    fireEvent.click(screen.getByText('手机号密码登录'))
    expect(password).toHaveAttribute('data-state', 'checked')
  })
})
