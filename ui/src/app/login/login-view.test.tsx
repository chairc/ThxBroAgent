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

import type { ReactElement } from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { I18nProvider } from '@/i18n/provider'
import { LoginBrandHeader } from './login-brand-header'
import { EmailLoginForm, PhoneLoginForm, SsoLoginPanel } from './login-forms'
import { LoginModeTabs } from './login-mode-tabs'
import { ThirdPartyLogin } from './third-party-login'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

/** 以中文语言包渲染登录页拆分出的展示组件 */
function renderWithI18n(node: ReactElement) {
  return render(<I18nProvider initialLocale="zh-CN">{node}</I18nProvider>)
}

describe('登录方式标签', () => {
  it('仅一种可用方式时隐藏，多种时点击触发切换', () => {
    const onSwitch = vi.fn()
    const { rerender } = renderWithI18n(
      <LoginModeTabs modes={['sso']} activeMode="sso" loading={false} onSwitch={onSwitch} />,
    )
    expect(screen.queryByRole('tablist')).toBeNull()

    rerender(
      <I18nProvider initialLocale="zh-CN">
        <LoginModeTabs
          modes={['sso', 'phone', 'email']}
          activeMode="sso"
          loading={false}
          onSwitch={onSwitch}
        />
      </I18nProvider>,
    )
    expect(screen.getByRole('tab', { name: '统一身份认证' })).toHaveAttribute('aria-selected', 'true')
    fireEvent.click(screen.getByRole('tab', { name: '邮箱登录' }))
    expect(onSwitch).toHaveBeenCalledWith('email')
  })
})

describe('登录页品牌区', () => {
  it('展示平台名称与标语行样式', () => {
    renderWithI18n(
      <LoginBrandHeader
        appName="ThxBro"
        appLogo=""
        appLogoDark=""
        brandLines={[{ text: '欢迎使用', style: 'accent' }]}
      />,
    )

    expect(screen.getByRole('heading', { name: 'ThxBro' })).toBeInTheDocument()
    expect(screen.getByText('欢迎使用')).toHaveClass('text-primary')
  })
})

describe('统一身份认证入口', () => {
  it('点击登录按钮触发 SSO 跳转回调', () => {
    const onTrigger = vi.fn()
    renderWithI18n(<SsoLoginPanel loading={false} onTrigger={onTrigger} />)

    fireEvent.click(screen.getByRole('button', { name: '统一身份认证登录' }))
    expect(onTrigger).toHaveBeenCalledTimes(1)
  })
})

describe('手机号密码登录表单', () => {
  it('过滤非数字手机号、切换密码可见性并提交', () => {
    const props = {
      phone: '',
      onPhoneChange: vi.fn(),
      password: 'secret',
      showPassword: false,
      loading: false,
      onPasswordChange: vi.fn(),
      onTogglePasswordVisibility: vi.fn(),
      onSubmit: vi.fn(),
    }
    renderWithI18n(<PhoneLoginForm {...props} />)

    fireEvent.change(screen.getByLabelText('手机号'), { target: { value: '138-0013-8000' } })
    expect(props.onPhoneChange).toHaveBeenLastCalledWith('13800138000')

    fireEvent.click(screen.getByRole('button', { name: '显示密码' }))
    expect(props.onTogglePasswordVisibility).toHaveBeenCalledTimes(1)

    fireEvent.change(screen.getByLabelText('密码'), { target: { value: 'next-secret' } })
    expect(props.onPasswordChange).toHaveBeenLastCalledWith('next-secret')

    fireEvent.click(screen.getByRole('button', { name: '登录' }))
    expect(props.onSubmit).toHaveBeenCalledTimes(1)
  })
})

describe('邮箱密码登录表单', () => {
  it('邮箱或密码为空时禁用提交，填写后可提交', () => {
    const onSubmit = vi.fn()
    const baseProps = {
      showPassword: false,
      loading: false,
      onEmailChange: vi.fn(),
      onPasswordChange: vi.fn(),
      onTogglePasswordVisibility: vi.fn(),
      onSubmit,
    }
    const { rerender } = renderWithI18n(
      <EmailLoginForm email="" password="" {...baseProps} />,
    )
    expect(screen.getByRole('button', { name: '登录' })).toBeDisabled()

    rerender(
      <I18nProvider initialLocale="zh-CN">
        <EmailLoginForm email="user@example.com" password="secret" {...baseProps} />
      </I18nProvider>,
    )
    const submit = screen.getByRole('button', { name: '登录' })
    expect(submit).toBeEnabled()
    fireEvent.click(submit)
    expect(onSubmit).toHaveBeenCalledTimes(1)
  })
})

describe('第三方登录入口', () => {
  it('无可用平台时不渲染，有平台时点击触发回调', () => {
    const onTrigger = vi.fn()
    const { container, rerender } = renderWithI18n(
      <ThirdPartyLogin providers={[]} loading={false} onTrigger={onTrigger} />,
    )
    expect(container).toBeEmptyDOMElement()

    rerender(
      <I18nProvider initialLocale="zh-CN">
        <ThirdPartyLogin
          providers={[{ code: 'github', display_name: 'GitHub', icon_url: null }]}
          loading={false}
          onTrigger={onTrigger}
        />
      </I18nProvider>,
    )
    fireEvent.click(screen.getByRole('button', { name: '使用 GitHub 继续' }))
    expect(onTrigger).toHaveBeenCalledWith('github')
  })
})
