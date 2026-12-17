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
import { I18nProvider } from '@/i18n/provider'
import { UserPermissionPanel } from './user-permission-panel'

const auth = vi.hoisted(() => ({ can: vi.fn(() => true) }))

const mocks = vi.hoisted(() => ({
  listPermissions: vi.fn(),
  listRoles: vi.fn(),
  updateRole: vi.fn(),
  listOrganizationPermissions: vi.fn(),
  listOrganizationRoles: vi.fn(),
  updateOrganizationRole: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))
vi.mock('@/lib/api', () => ({ adminApi: mocks }))
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))
vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: auth.can }),
}))

const PERMISSION = {
  code: 'org.read',
  resource: 'org',
  action: 'read',
  category: 'organization',
  surface: 'organization',
  name: 'View organization',
  description: '',
  is_builtin: true,
}

const ADMIN_PERMISSION = {
  code: 'admin.users.write',
  resource: 'admin.users',
  action: 'write',
  category: 'admin',
  surface: 'admin',
  name: 'Edit users',
  description: '',
  is_builtin: true,
}

const PAGE_PERMISSION = {
  code: 'page.organization.overview',
  resource: 'page.organization',
  action: 'view',
  category: 'page',
  surface: 'organization',
  name: 'Organization overview',
  description: '',
  is_builtin: true,
}

const PLATFORM_ADMIN_ROLE = {
  role_id: 'role-platform-admin',
  org_id: null,
  key: 'admin',
  name: 'Platform Admin',
  description: '',
  is_system: true,
  scope: 'platform' as const,
  permission_codes: [],
  assignment_count: 0,
}

function renderPanel(orgId?: string) {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <UserPermissionPanel orgId={orgId} />
    </I18nProvider>,
  )
}

const ORG_OWNER_ROLE = {
  role_id: 'role-owner',
  org_id: null,
  key: 'owner',
  name: 'Owner',
  description: '',
  is_system: true,
  scope: 'organization' as const,
  permission_codes: [],
  assignment_count: 1,
}

describe('UserPermissionPanel', () => {
  beforeEach(() => {
    auth.can.mockReset()
    auth.can.mockReturnValue(true)
    Object.values(mocks).forEach((fn) => fn.mockReset())
    mocks.listPermissions.mockResolvedValue({
      permissions: [PERMISSION],
      categories: { organization: [PERMISSION] },
    })
    mocks.listRoles.mockResolvedValue({ roles: [PLATFORM_ADMIN_ROLE] })
    mocks.updateRole.mockResolvedValue({})
  })

  it('缺少 admin.permissions.read 时提示无权限且不请求目录', async () => {
    auth.can.mockImplementation((code: string) => code === 'page.admin.permissions')
    renderPanel()

    expect(await screen.findByText('您没有查看权限目录的权限。')).toBeInTheDocument()
    expect(mocks.listPermissions).not.toHaveBeenCalled()
  })

  it('按作用面分组展示权限码', async () => {
    renderPanel()

    expect(await screen.findByText('组织管理')).toBeInTheDocument()
    expect(screen.getByText('org.read')).toBeInTheDocument()
  })

  it('作用面内按分类区分页面访问与管理操作', async () => {
    mocks.listPermissions.mockResolvedValue({
      permissions: [PERMISSION, PAGE_PERMISSION],
      categories: { organization: [PERMISSION], page: [PAGE_PERMISSION] },
    })

    renderPanel()

    expect(await screen.findByText('组织管理')).toBeInTheDocument()
    // 同一作用面内，页面访问类与管理操作类分为两组（行内分类徽标同名，用 getAllByText）
    expect(screen.getAllByText('管理端页面访问').length).toBeGreaterThan(0)
    expect(screen.getByText('page.organization.overview')).toBeInTheDocument()
    expect(screen.getByText('org.read')).toBeInTheDocument()
  })

  it('平台管理员角色可在权限管理中勾选并保存，且只显示平台类权限', async () => {
    mocks.listPermissions.mockResolvedValue({
      permissions: [PERMISSION, ADMIN_PERMISSION],
      categories: { organization: [PERMISSION], admin: [ADMIN_PERMISSION] },
    })
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: /分配权限/ }))

    const checkbox = await screen.findByRole('checkbox', { name: /admin\.users\.write/ })
    expect(screen.queryByRole('checkbox', { name: /org\.read/ })).toBeNull()
    await waitFor(() => expect(checkbox).not.toBeDisabled())
    fireEvent.click(checkbox)
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.updateRole).toHaveBeenCalled())
    expect(mocks.updateRole).toHaveBeenCalledWith(
      PLATFORM_ADMIN_ROLE.role_id,
      { permission_codes: [ADMIN_PERMISSION.code] },
    )
  })

  it('组织内置 owner 角色可分配权限', async () => {
    mocks.listOrganizationPermissions.mockResolvedValue({
      permissions: [PERMISSION],
      categories: { organization: [PERMISSION] },
    })
    mocks.listOrganizationRoles.mockResolvedValue({ roles: [ORG_OWNER_ROLE] })
    mocks.updateOrganizationRole.mockResolvedValue(ORG_OWNER_ROLE)

    renderPanel('org-1')

    fireEvent.click(await screen.findByRole('button', { name: /分配权限/ }))

    const checkbox = await screen.findByRole('checkbox')
    await waitFor(() => expect(checkbox).not.toBeDisabled())
    fireEvent.click(checkbox)
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.updateOrganizationRole).toHaveBeenCalledWith(
      'org-1',
      ORG_OWNER_ROLE.role_id,
      { permission_codes: [PERMISSION.code] },
    ))
  })
})
