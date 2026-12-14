import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { GeneralConfig } from './general-config'
import { I18nProvider } from '@/i18n/provider'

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
  useAuth: () => ({ user: { role: 'super_admin' }, can: () => true }),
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

describe('GeneralConfig 登录配置', () => {
  beforeEach(() => {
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
