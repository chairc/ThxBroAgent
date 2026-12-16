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
import { fireEvent, render, screen } from '@testing-library/react'
import LoginPage from './page'
import { I18nProvider } from '@/i18n/provider'

const mocks = vi.hoisted(() => ({
  getRegistrationMethods: vi.fn(),
  getLoginMethods: vi.fn(),
  requestRegistrationChallenge: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}))

vi.mock('@/lib/api', () => ({ authApi: mocks }))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    ssoLogin: vi.fn(),
    handleSSOCallback: vi.fn(),
    passwordLogin: vi.fn(),
    emailLogin: vi.fn(),
    registerEmail: vi.fn(),
    thirdPartyLogin: vi.fn(),
  }),
}))

vi.mock('@/providers/app-settings-provider', () => ({
  useAppSettings: () => ({
    app_name: 'ThxBro',
    app_logo: '',
    app_logo_dark: '',
    login_brand_lines: [],
  }),
}))

/** 渲染登录页并在注册渠道就绪后打开注册表单 */
async function openRegistration() {
  render(
    <I18nProvider initialLocale="zh-CN">
      <LoginPage />
    </I18nProvider>,
  )
  fireEvent.click(await screen.findByRole('button', { name: '创建账号' }))
}

describe('登录页注册渠道', () => {
  beforeEach(() => {
    mocks.getLoginMethods.mockReset()
    mocks.getRegistrationMethods.mockReset()
    mocks.requestRegistrationChallenge.mockReset()
    mocks.getLoginMethods.mockResolvedValue({
      sso_enabled: true,
      phone_login_enabled: true,
      email_login_enabled: false,
      third_party: [],
    })
  })

  it('仅开放邮箱注册，不展示手机号与地区选择', async () => {
    mocks.getRegistrationMethods.mockResolvedValue({
      enabled: true,
      methods: [{ code: 'email', display_name: 'Email' }],
    })

    await openRegistration()

    expect(await screen.findByLabelText('邮箱地址')).toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: '手机号' })).toBeNull()
    expect(screen.queryByRole('combobox', { name: '国家/地区' })).toBeNull()
    expect(screen.getByRole('button', { name: '发送验证码' })).toBeInTheDocument()
  })

  it('按配置展示统一身份认证、手机号密码与邮箱主标签', async () => {
    mocks.getRegistrationMethods.mockResolvedValue({ enabled: false, methods: [] })
    mocks.getLoginMethods.mockResolvedValue({
      sso_enabled: true,
      phone_login_enabled: true,
      email_login_enabled: true,
      third_party: [],
    })

    render(
      <I18nProvider initialLocale="zh-CN">
        <LoginPage />
      </I18nProvider>,
    )

    expect(await screen.findByRole('tab', { name: '统一身份认证' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: '手机号登录' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('tab', { name: '邮箱登录' }))
    expect(await screen.findByLabelText('邮箱地址')).toBeInTheDocument()
  })
})
