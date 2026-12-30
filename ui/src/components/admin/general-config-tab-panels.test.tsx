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

import type { ComponentProps } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import type { UiSettings } from '@/lib/api'
import {
  GeneralConfigTabPanels,
  type GeneralConfigTabKey,
} from './general-config-tab-panels'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

type PanelsProps = ComponentProps<typeof GeneralConfigTabPanels>

const brand: UiSettings = {
  app_name: 'ThxBro',
  app_nickname: '小助手',
  app_creator: '团队',
  app_logo: '',
  app_logo_dark: '',
  app_header_mode: 'icon',
  app_banner: '',
  app_banner_dark: '',
  login_brand_lines: [{ text: '标语一', style: 'subtle' }],
  nav: { knowledge: true, skills: false, plugins: true, more: true, more_items: {} },
}

/** 构造标签页面板默认属性 */
function createProps(overrides: Partial<PanelsProps> = {}): PanelsProps {
  return {
    currentTab: 'brand',
    isSuperAdmin: true,
    brand,
    config: {},
    authConfig: {
      sso_enabled: true,
      phone_login_enabled: true,
      email_login_enabled: true,
      third_party_enabled: false,
      registration_enabled: false,
      email_registration_enabled: false,
      third_party_registration_enabled: false,
      third_party_contact_requirement: 'none',
    },
    emailConfig: {
      host: '',
      port: 587,
      username: '',
      sender: '',
      use_ssl: false,
      use_starttls: true,
      has_password: false,
    },
    emailPassword: '',
    emailPortValid: true,
    emailFormReady: false,
    canWriteSettings: true,
    saving: false,
    savingAuth: false,
    savingBrand: false,
    motionEnabled: false,
    imageFileNames: {},
    onUpdateBrandField: vi.fn(),
    onUpdateHeaderMode: vi.fn(),
    onToggleNav: vi.fn(),
    onAddBrandLine: vi.fn(),
    onUpdateBrandLine: vi.fn(),
    onRemoveBrandLine: vi.fn(),
    onPickImage: vi.fn(),
    onRegisterImageInput: vi.fn(),
    onImageChange: vi.fn(),
    onClearBrandImage: vi.fn(),
    onSaveBrand: vi.fn(),
    onToggleAuthField: vi.fn(),
    onContactRequirementChange: vi.fn(),
    onSaveAuth: vi.fn(),
    onUpdateEmailConfig: vi.fn(),
    onEmailPasswordChange: vi.fn(),
    onSaveEmail: vi.fn(),
    onTestEmail: vi.fn(),
    onUpdateAgentField: vi.fn(),
    onSaveAgent: vi.fn(),
    ...overrides,
  }
}

/** 渲染指定标签页的通用配置表单 */
function renderPanels(currentTab: GeneralConfigTabKey, overrides: Partial<PanelsProps> = {}) {
  const props = createProps({ currentTab, ...overrides })
  render(
    <I18nProvider initialLocale="zh-CN">
      <GeneralConfigTabPanels {...props} />
    </I18nProvider>,
  )
  return props
}

describe('GeneralConfigTabPanels', () => {
  it('品牌面板展示当前值并转发字段编辑、新增标语与保存回调', () => {
    const props = renderPanels('brand')

    const nameInput = screen.getByLabelText('平台名称')
    expect(nameInput).toHaveValue('ThxBro')
    fireEvent.change(nameInput, { target: { value: 'NewName' } })
    expect(props.onUpdateBrandField).toHaveBeenCalledWith('app_name', 'NewName')

    fireEvent.click(screen.getByRole('button', { name: '添加一行' }))
    expect(props.onAddBrandLine).toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: '保存平台设置' }))
    expect(props.onSaveBrand).toHaveBeenCalled()
  })

  it('品牌面板在 Banner 标题模式下展示 Banner 上传区域', () => {
    renderPanels('brand', {
      brand: { ...brand, app_header_mode: 'banner' },
    })

    expect(screen.getByText('展示单张 Banner 图片, 按图片原始宽高比自适应标题栏')).toBeInTheDocument()
  })

  it('侧边栏面板展示常驻入口并转发开关与保存回调', () => {
    const props = renderPanels('nav')

    expect(screen.getByText('工作区')).toBeInTheDocument()
    expect(screen.getAllByText('常驻显示')).toHaveLength(4)

    const switches = screen.getAllByRole('switch')
    fireEvent.click(switches[0])
    expect(props.onToggleNav).toHaveBeenCalledWith('knowledge', false)

    fireEvent.click(screen.getByRole('button', { name: '保存侧边栏设置' }))
    expect(props.onSaveBrand).toHaveBeenCalled()
  })

  it('邮箱面板展示端口错误、禁用保存并转发字段编辑', () => {
    const props = renderPanels('email', {
      emailPortValid: false,
      emailFormReady: false,
    })

    expect(screen.getByText('端口需为 1-65535 之间的整数')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '保存邮箱配置' })).toBeDisabled()

    fireEvent.change(screen.getByLabelText('SMTP 主机'), {
      target: { value: 'smtp.example.com' },
    })
    expect(props.onUpdateEmailConfig).toHaveBeenCalledWith({ host: 'smtp.example.com' })

    fireEvent.change(screen.getByRole('spinbutton'), { target: { value: '70000' } })
    expect(props.onUpdateEmailConfig).toHaveBeenCalledWith({ port: 70000 })
  })

  it('Agent 面板在无写权限时只读并隐藏保存按钮', () => {
    renderPanels('agent', {
      canWriteSettings: false,
      config: { max_iterations: 10 },
    })

    expect(screen.getByText('只读模式：可查看配置，无编辑权限。')).toBeInTheDocument()
    expect(screen.getByDisplayValue('10')).toBeDisabled()
    expect(screen.queryByRole('button', { name: '保存配置' })).toBeNull()
  })

  it('Agent 面板在有写权限时启用输入并转发保存回调', () => {
    const props = renderPanels('agent', {
      config: { max_iterations: 10 },
    })

    const iterations = screen.getByDisplayValue('10')
    expect(iterations).not.toBeDisabled()
    fireEvent.change(iterations, { target: { value: '12' } })
    expect(props.onUpdateAgentField).toHaveBeenCalledWith('max_iterations', 12)

    fireEvent.click(screen.getByRole('button', { name: '保存配置' }))
    expect(props.onSaveAgent).toHaveBeenCalled()
  })

  it('非超管不渲染超管专属标签页，品牌未加载时也不渲染品牌面板', () => {
    renderPanels('brand', { isSuperAdmin: false })
    expect(screen.queryByLabelText('平台名称')).toBeNull()
  })
})
