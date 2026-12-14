import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { I18nProvider } from '@/i18n/provider'

const state = vi.hoisted(() => ({
  features: { organization_console: false } as Record<string, boolean>,
  isAdmin: false,
  isOrgManager: true,
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
  usePathname: () => '/organization',
  useSearchParams: () => new URLSearchParams(),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    isAdmin: state.isAdmin,
    isOrgManager: state.isOrgManager,
    can: () => false,
    activeOrganization: state.isOrgManager
      ? { org_id: 'org-1', name: 'Design', roles: [] }
      : null,
    managedOrganizations: state.isOrgManager
      ? [{
          org_id: 'org-1', name: 'Design', slug: 'design', roles: [],
          permissions: [], is_owner: true, is_manager: true, status: 'active',
        }]
      : [],
    switchOrganization: vi.fn(),
  }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => state.features,
}))

vi.mock('@/components/ui/sidebar', () => ({
  // PageHeader 内含 SidebarTrigger，测试环境以桩替换，仅需提供 Provider 上下文
  SidebarProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  SidebarTrigger: () => <span data-testid="sidebar-trigger" />,
  HEADER_SIDEBAR_TRIGGER_CLASS: 'header-sidebar-trigger',
}))

vi.mock('@/components/admin/user-center', () => ({
  UserCenter: () => <div data-testid="legacy-org-management" />,
}))

vi.mock('./organization-console', () => ({
  OrganizationConsole: () => <div data-testid="organization-console" />,
}))

import { OrganizationEntry } from './organization-entry'

function renderEntry() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <OrganizationEntry />
    </I18nProvider>,
  )
}

describe('OrganizationEntry', () => {
  it('控制台开关关闭时组织管理员沿用现有组织管理界面', () => {
    state.features = { organization_console: false }
    state.isAdmin = false
    state.isOrgManager = true

    renderEntry()

    expect(screen.getByTestId('legacy-org-management')).toBeTruthy()
    expect(screen.queryByTestId('organization-console')).toBeNull()
    // 标题区与原 /admin 一致：显示「系统管理」标题
    expect(screen.getByRole('heading', { name: '系统管理' })).toBeTruthy()
  })

  it('控制台开关开启时渲染独立组织控制台', () => {
    state.features = { organization_console: true }
    state.isAdmin = false
    state.isOrgManager = true

    renderEntry()

    expect(screen.getByTestId('organization-console')).toBeTruthy()
  })

  it('平台管理员进入时渲染组织控制台（未开启则展示禁用说明）', () => {
    state.features = { organization_console: false }
    state.isAdmin = true
    state.isOrgManager = false

    renderEntry()

    expect(screen.getByTestId('organization-console')).toBeTruthy()
  })
})
