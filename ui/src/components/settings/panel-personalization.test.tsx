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
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { PanelPersonalization } from './panel-personalization'
import { I18nProvider } from '@/i18n/provider'

const mocks = vi.hoisted(() => ({
  getAssistantStyle: vi.fn(),
  updateAssistantStyle: vi.fn(),
  auth: { isAuthenticated: true },
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ isAuthenticated: mocks.auth.isAuthenticated }),
}))

vi.mock('@/lib/api', () => ({ userSettingsApi: mocks }))

/** 渲染个性化面板(英文源文案, 便于按文案断言) */
function renderPanel() {
  return render(
    <I18nProvider initialLocale="en-US" i18nEnabled>
      <PanelPersonalization />
    </I18nProvider>,
  )
}

describe('PanelPersonalization', () => {
  beforeEach(() => {
    mocks.getAssistantStyle.mockReset()
    mocks.updateAssistantStyle.mockReset()
    mocks.auth.isAuthenticated = true
    mocks.getAssistantStyle.mockResolvedValue({
      tone: 'concise',
      persona_preset: 'engineer',
      persona_text: '',
      updated_at: null,
    })
    mocks.updateAssistantStyle.mockImplementation(async (params) => ({
      ...params,
      updated_at: '2026-12-10T10:00:00',
    }))
  })

  it('回填服务端已保存的语气与人设, 未改动时保存按钮禁用', async () => {
    renderPanel()

    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Concise' })).toHaveAttribute(
        'aria-pressed',
        'true',
      ),
    )
    expect(screen.getByRole('button', { name: 'Persona' })).toHaveTextContent('Senior engineer')
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Reset to default' })).toBeEnabled()
  })

  it('切换语气后保存, 提交完整三元组', async () => {
    renderPanel()
    await screen.findByRole('button', { name: 'Concise' })

    fireEvent.click(screen.getByRole('button', { name: 'Warm' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(mocks.updateAssistantStyle).toHaveBeenCalledWith({
        tone: 'warm',
        persona_preset: 'engineer',
        persona_text: '',
      }),
    )
    await waitFor(() => expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled())
  })

  it('选择自定义人设后展示 500 字上限的文本框与字数提示', async () => {
    renderPanel()
    await screen.findByRole('button', { name: 'Persona' })

    fireEvent.click(screen.getByRole('button', { name: 'Persona' }))
    fireEvent.click(screen.getByText('Custom'))

    const textarea = screen.getByLabelText('Persona description')
    expect(textarea).toHaveAttribute('maxlength', '500')
    expect(screen.getByText('0/500 characters')).toBeInTheDocument()

    fireEvent.change(textarea, { target: { value: 'Be terse' } })
    expect(screen.getByText('8/500 characters')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(mocks.updateAssistantStyle).toHaveBeenCalledWith({
        tone: 'concise',
        persona_preset: 'custom',
        persona_text: 'Be terse',
      }),
    )
  })

  it('恢复默认会保存默认值(服务端据此停止注入风格)', async () => {
    mocks.getAssistantStyle.mockResolvedValue({
      tone: 'humorous',
      persona_preset: 'teacher',
      persona_text: '',
      updated_at: null,
    })
    renderPanel()
    await screen.findByRole('button', { name: 'Humorous' })

    fireEvent.click(screen.getByRole('button', { name: 'Reset to default' }))

    await waitFor(() =>
      expect(mocks.updateAssistantStyle).toHaveBeenCalledWith({
        tone: 'default',
        persona_preset: 'none',
        persona_text: '',
      }),
    )
  })

  it('加载失败展示重试入口', async () => {
    mocks.getAssistantStyle.mockRejectedValue(new Error('boom'))
    renderPanel()

    expect(await screen.findByText('Failed to load personalization')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Retry' })).toBeEnabled()
  })

  it('保存失败保留草稿并提示错误', async () => {
    mocks.updateAssistantStyle.mockRejectedValue(new Error('save failed'))
    renderPanel()
    await screen.findByRole('button', { name: 'Concise' })

    fireEvent.click(screen.getByRole('button', { name: 'Humorous' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(mocks.updateAssistantStyle).toHaveBeenCalled())
    expect(screen.getByRole('button', { name: 'Humorous' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
  })

  it('未登录只展示登录入口, 不请求设置', () => {
    mocks.auth.isAuthenticated = false
    renderPanel()

    expect(screen.getByText('Sign in to view your profile.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign In' })).toBeInTheDocument()
    expect(mocks.getAssistantStyle).not.toHaveBeenCalled()
  })
})
