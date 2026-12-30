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

import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { I18nProvider } from '@/i18n/provider'
import { EmailRegistrationPanel } from './email-registration-panel'

const mocks = vi.hoisted(() => ({
  requestRegistrationChallenge: vi.fn(),
  registerEmail: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/lib/api', () => ({
  authApi: {
    requestRegistrationChallenge: mocks.requestRegistrationChallenge,
  },
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    registerEmail: mocks.registerEmail,
  }),
}))

/** 渲染注册面板并返回各回调桩 */
function renderPanel(options: { open?: boolean; email?: string } = {}) {
  const props = {
    open: options.open ?? true,
    email: options.email ?? '',
    onEmailChange: vi.fn(),
    loading: false,
    onLoadingChange: vi.fn(),
    onError: vi.fn(),
    onOpen: vi.fn(),
    onBack: vi.fn(),
    onRegistered: vi.fn(),
  }
  const view = render(
    <I18nProvider initialLocale="zh-CN">
      <EmailRegistrationPanel {...props} />
    </I18nProvider>,
  )
  return { ...props, ...view }
}

describe('邮箱注册面板', () => {
  beforeEach(() => {
    mocks.requestRegistrationChallenge.mockReset()
    mocks.registerEmail.mockReset()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('关闭时展示注册入口并触发打开回调', () => {
    const props = renderPanel({ open: false })

    fireEvent.click(screen.getByRole('button', { name: '创建账号' }))

    expect(props.onOpen).toHaveBeenCalledTimes(1)
    expect(screen.queryByLabelText('邮箱地址')).toBeNull()
  })

  it('发送验证码后按 1 秒倒计时更新重发按钮', async () => {
    vi.useFakeTimers()
    mocks.requestRegistrationChallenge.mockResolvedValue({ challenge_id: 'challenge-1', resend_after: 2 })
    renderPanel({ email: 'user@example.com' })

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: '发送验证码' }))
    })

    expect(mocks.requestRegistrationChallenge).toHaveBeenCalledWith({
      channel: 'email',
      address: 'user@example.com',
    })
    expect(screen.getByRole('button', { name: '2 秒后可重新发送' })).toBeDisabled()

    await act(async () => {
      vi.advanceTimersByTime(1000)
    })
    expect(screen.getByRole('button', { name: '1 秒后可重新发送' })).toBeInTheDocument()

    await act(async () => {
      vi.advanceTimersByTime(1000)
    })
    expect(screen.getByRole('button', { name: '发送验证码' })).toBeInTheDocument()
  })

  it('提交注册请求并通知成功回调', async () => {
    mocks.requestRegistrationChallenge.mockResolvedValue({ challenge_id: 'challenge-1', resend_after: 0 })
    mocks.registerEmail.mockResolvedValue(undefined)
    const props = renderPanel({ email: ' user@example.com ' })

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: '发送验证码' }))
    })

    fireEvent.change(screen.getByLabelText('验证码'), { target: { value: '123456' } })
    fireEvent.change(screen.getByLabelText('用户名'), { target: { value: ' alice ' } })
    fireEvent.change(screen.getByLabelText('密码（至少 8 位）'), { target: { value: 'secret123' } })

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: '创建账号' }))
    })

    expect(mocks.registerEmail).toHaveBeenCalledWith({
      address: 'user@example.com',
      challenge_id: 'challenge-1',
      verification_code: '123456',
      username: 'alice',
      password: 'secret123',
    })
    expect(props.onLoadingChange).toHaveBeenNthCalledWith(1, true)
    expect(props.onLoadingChange).toHaveBeenNthCalledWith(2, false)
    expect(props.onRegistered).toHaveBeenCalledTimes(1)
  })

  it('返回登录按钮触发返回回调', () => {
    const props = renderPanel({ email: 'user@example.com' })

    fireEvent.click(screen.getByRole('button', { name: '返回登录' }))

    expect(props.onBack).toHaveBeenCalledTimes(1)
  })
})
