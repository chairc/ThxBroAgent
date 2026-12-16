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
import { render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { UserCenter } from './user-center'

const state = vi.hoisted(() => ({
  features: { subscription_plan: false },
  isSuperAdmin: true,
  isAdmin: true,
  isOrgManager: false,
  canCodes: [
    'page.admin.users',
    'page.admin.roles',
    'page.admin.permissions',
    'page.admin.organizations',
  ] as string[],
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
  usePathname: () => '/admin',
  useSearchParams: () => new URLSearchParams('tab=users'),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    isSuperAdmin: state.isSuperAdmin,
    isAdmin: state.isAdmin,
    isOrgManager: state.isOrgManager,
    can: (code: string) => state.isSuperAdmin || state.canCodes.includes(code),
    activeOrganization: state.isOrgManager
      ? { org_id: 'org-1', name: 'Design', roles: [] }
      : null,
    managedOrganizations: state.isOrgManager
      ? [{ org_id: 'org-1', name: 'Design', slug: 'design', roles: [], permissions: [], is_owner: true, is_manager: true, status: 'active' }]
      : [],
    switchOrganization: vi.fn(),
  }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: false }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => state.features,
}))

vi.mock('./user-management', () => ({
  UserManagement: () => <div data-testid="members-view" />,
}))

vi.mock('./org-user-management', () => ({
  OrganizationUserManagement: () => <div data-testid="org-members-view" />,
}))

vi.mock('./user-organization-panel', () => ({
  UserOrganizationPanel: () => <div data-testid="organizations-view" />,
}))

vi.mock('./user-role-panel', () => ({
  UserRolePanel: () => <div data-testid="roles-view" />,
}))

vi.mock('./user-permission-panel', () => ({
  UserPermissionPanel: () => <div data-testid="permissions-view" />,
}))

vi.mock('./user-plan-panel', () => ({
  UserPlanPanel: () => <div data-testid="plans-view" />,
}))

function renderCenter() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <UserCenter mcpServers={[]} a2aServers={[]} />
    </I18nProvider>,
  )
}

describe('UserCenter', () => {
  it('默认展示四个必备分区', () => {
    state.features = { subscription_plan: false }
    state.isSuperAdmin = true
    state.isAdmin = true
    state.isOrgManager = false

    renderCenter()

    expect(screen.getByRole('navigation')).toBeTruthy()
    expect(screen.getByTitle('用户管理')).toBeTruthy()
    expect(screen.getByTitle('角色管理')).toBeTruthy()
    expect(screen.getByTitle('权限管理')).toBeTruthy()
    expect(screen.getByTitle('组织管理')).toBeTruthy()
    expect(screen.queryByTitle('计划')).toBeNull()
  })

  it('计划开关开启时追加计划分区', () => {
    state.features = { subscription_plan: true }
    state.isSuperAdmin = true
    state.isAdmin = true
    state.isOrgManager = false

    renderCenter()

    expect(screen.getByTitle('计划')).toBeTruthy()
  })

  it('组织管理员展示四分区并使用组织用户视图', () => {
    state.features = { subscription_plan: true }
    state.isSuperAdmin = false
    state.isAdmin = false
    state.isOrgManager = true

    renderCenter()

    expect(screen.getByRole('navigation')).toBeTruthy()
    expect(screen.getByTestId('org-members-view')).toBeTruthy()
    expect(screen.queryByTitle('计划')).toBeNull()
  })

  it('平台管理员按页面码仅展示已授予的分区', () => {
    state.features = { subscription_plan: true }
    state.isSuperAdmin = false
    state.isAdmin = true
    state.isOrgManager = false
    state.canCodes = ['page.admin.users', 'page.admin.roles']

    renderCenter()

    expect(screen.getByTitle('用户管理')).toBeTruthy()
    expect(screen.getByTitle('角色管理')).toBeTruthy()
    expect(screen.queryByTitle('权限管理')).toBeNull()
    expect(screen.queryByTitle('组织管理')).toBeNull()
    expect(screen.queryByTitle('计划')).toBeNull()
  })

  it('平台管理员持 billing.plan.manage 时展示计划分区', () => {
    state.features = { subscription_plan: true }
    state.isSuperAdmin = false
    state.isAdmin = true
    state.isOrgManager = false
    state.canCodes = ['billing.plan.manage']

    renderCenter()

    expect(screen.getByTestId('plans-view')).toBeTruthy()
  })

  it('平台管理员持组织页面码时展示组织管理分区', () => {
    state.features = { subscription_plan: false }
    state.isSuperAdmin = false
    state.isAdmin = true
    state.isOrgManager = false
    state.canCodes = ['page.admin.users', 'page.admin.organizations']

    renderCenter()

    expect(screen.getByTitle('组织管理')).toBeTruthy()
    expect(screen.queryByTitle('计划')).toBeNull()
  })
})
