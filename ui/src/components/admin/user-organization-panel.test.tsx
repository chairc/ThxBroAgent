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
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'

const state = vi.hoisted(() => ({
  isSuperAdmin: false,
  isAdmin: true,
  subscriptionPlan: false,
  canReadOrganizations: true,
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
  usePathname: () => '/admin',
  useSearchParams: () => new URLSearchParams('tab=users&view=organizations'),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    isSuperAdmin: state.isSuperAdmin,
    isAdmin: state.isAdmin,
    isOrgManager: false,
    can: (code: string) => state.isSuperAdmin
      || code === 'page.admin.organizations'
      || (code === 'admin.organizations.read' && state.canReadOrganizations),
    activeOrganization: null,
    managedOrganizations: [],
    switchOrganization: vi.fn(),
  }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => ({ subscription_plan: state.subscriptionPlan }),
}))

const listOrganizations = vi.fn()
const deleteOrganization = vi.fn()
const listUsers = vi.fn()
const listOrganizationUsers = vi.fn()
const listOrganizationRoles = vi.fn()
const updateOrganization = vi.fn()
const assignOrganizationSubscription = vi.fn()
const listPlans = vi.fn()
const getOrganization = vi.fn()
const searchOrganizationCandidates = vi.fn()
const addOrganizationUser = vi.fn()

vi.mock('@/lib/api', () => ({
  adminApi: {
    listOrganizations: (...args: unknown[]) => listOrganizations(...args),
    deleteOrganization: (...args: unknown[]) => deleteOrganization(...args),
    listUsers: (...args: unknown[]) => listUsers(...args),
    listOrganizationUsers: (...args: unknown[]) => listOrganizationUsers(...args),
    listOrganizationRoles: (...args: unknown[]) => listOrganizationRoles(...args),
    updateOrganization: (...args: unknown[]) => updateOrganization(...args),
    assignOrganizationSubscription: (...args: unknown[]) => assignOrganizationSubscription(...args),
    listPlans: (...args: unknown[]) => listPlans(...args),
    getOrganization: (...args: unknown[]) => getOrganization(...args),
    searchOrganizationCandidates: (...args: unknown[]) => searchOrganizationCandidates(...args),
    addOrganizationUser: (...args: unknown[]) => addOrganizationUser(...args),
  },
}))

import { UserOrganizationPanel } from './user-organization-panel'

const ORG = {
  org_id: 'org-1',
  slug: 'design',
  name: 'Design Center',
  description: '',
  owner_user_id: 'u1',
  owner_username: 'alice',
  status: 'active',
  member_count: 3,
  plan_key: null,
  created_at: '2026-12-14T00:00:00Z',
}

function renderPanel(orgId?: string) {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <UserOrganizationPanel orgId={orgId} />
    </I18nProvider>,
  )
}

describe('UserOrganizationPanel（平台管理员只读）', () => {
  beforeEach(() => {
    state.isSuperAdmin = false
    state.isAdmin = true
    state.subscriptionPlan = false
    state.canReadOrganizations = true
    ;[
      listOrganizations, deleteOrganization, listUsers, listOrganizationUsers,
      listOrganizationRoles, updateOrganization, assignOrganizationSubscription, listPlans,
      getOrganization, searchOrganizationCandidates, addOrganizationUser,
    ].forEach((fn) => fn.mockReset())
  })

  it('缺少 admin.organizations.read 时提示无权限且不请求组织列表', async () => {
    state.isSuperAdmin = false
    state.isAdmin = true
    state.canReadOrganizations = false

    renderPanel()

    expect(await screen.findByText('您没有查看组织管理的权限。')).toBeInTheDocument()
    expect(listOrganizations).not.toHaveBeenCalled()
  })

  it('非超管隐藏新建/导入/归档与批量选择，仅保留列表与成员查看', async () => {
    state.isSuperAdmin = false
    listOrganizations.mockResolvedValue({
      organizations: [ORG],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })

    renderPanel()

    await waitFor(() => expect(screen.getByText('Design Center')).toBeTruthy())
    expect(screen.queryByTitle('组织管理')).toBeNull()
    // 写操作入口全部隐藏
    expect(screen.queryByText('新建组织')).toBeNull()
    expect(screen.queryByText('批量归档')).toBeNull()
    expect(screen.queryByLabelText(/归档/)).toBeNull()
    expect(screen.queryByLabelText('删除组织')).toBeNull()
    expect(screen.queryByLabelText('编辑组织')).toBeNull()
    // 只读查看入口保留
    expect(screen.getByText('成员')).toBeTruthy()
  })

  it('超管保留完整管理入口', async () => {
    state.isSuperAdmin = true
    listOrganizations.mockResolvedValue({
      organizations: [ORG],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })
    deleteOrganization.mockResolvedValue(undefined)

    renderPanel()

    await waitFor(() => expect(screen.getByText('Design Center')).toBeTruthy())
    expect(screen.getByText('新建组织')).toBeTruthy()
    expect(screen.getByLabelText(/归档/)).toBeTruthy()
    expect(screen.getByLabelText('删除组织')).toBeTruthy()

    fireEvent.click(screen.getByLabelText('删除组织'))
    await waitFor(() => expect(screen.getByText(/确认删除组织/)).toBeTruthy())
    fireEvent.click(screen.getByRole('button', { name: '删除' }))
    await waitFor(() => expect(deleteOrganization).toHaveBeenCalledWith('org-1'))
  })

  it('组织列表计划展示计划名称而非 UUID', async () => {
    state.isSuperAdmin = false
    state.subscriptionPlan = true
    listOrganizations.mockResolvedValue({
      organizations: [{
        ...ORG,
        plan_key: '609aba0d-62e3-5b51-b639-dd139bc0539d',
        plan_name: 'Pro',
      }],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })

    renderPanel()

    await waitFor(() => expect(screen.getByText('Design Center')).toBeTruthy())
    expect(screen.getByText('计划: 专业版')).toBeTruthy()
    expect(screen.queryByText(/609aba0d-62e3-5b51-b639-dd139bc0539d/)).toBeNull()
  })

  it('新建组织弹窗的计划选项仅包含组织套餐', async () => {
    state.isSuperAdmin = true
    state.subscriptionPlan = true
    listOrganizations.mockResolvedValue({
      organizations: [ORG],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })
    listPlans.mockResolvedValue({
      plans: [
        {
          key: 'personal-plan', name: 'Personal Only', rank: 0, description: '',
          is_default: false, is_public: true, status: 'active', scope: 'personal', entitlements: {},
        },
        {
          key: 'org-plan', name: 'Org Only', rank: 10, description: '',
          is_default: false, is_public: true, status: 'active', scope: 'organization', entitlements: {},
        },
        {
          key: 'both-plan', name: 'Legacy Both', rank: 20, description: '',
          is_default: false, is_public: true, status: 'active', scope: 'both', entitlements: {},
        },
        {
          key: 'disabled-org', name: 'Disabled Org', rank: 30, description: '',
          is_default: false, is_public: true, status: 'disabled', scope: 'organization', entitlements: {},
        },
      ],
    })

    renderPanel()
    await screen.findByText('Design Center')
    fireEvent.click(screen.getByText('新建组织'))
    const dialog = await screen.findByRole('dialog')
    fireEvent.click(await within(dialog).findByRole('button', { name: '计划' }))

    expect(screen.getByText('Org Only')).toBeTruthy()
    expect(screen.getByText('Legacy Both')).toBeTruthy()
    expect(screen.queryByText('Personal Only')).toBeNull()
    expect(screen.queryByText('Disabled Org')).toBeNull()
  })

  it('新建组织弹窗的属主候选只查询普通用户', async () => {
    state.isSuperAdmin = true
    listOrganizations.mockResolvedValue({
      organizations: [ORG],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })
    listUsers.mockResolvedValue({ users: [], pagination: { page: 1, page_size: 20, total: 0, total_pages: 0 } })

    renderPanel()

    fireEvent.click(await screen.findByText('新建组织'))
    const input = await screen.findByLabelText('属主')
    fireEvent.focus(input)

    await waitFor(() => expect(listUsers).toHaveBeenCalledWith(
      expect.objectContaining({ role: 'user' }),
    ))
  })

  it('成员弹窗可为普通成员转移所有权', async () => {
    state.isSuperAdmin = true
    listOrganizations.mockResolvedValue({
      organizations: [ORG],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })
    listOrganizationUsers.mockResolvedValue({
      org_id: 'org-1',
      members: [
        { user_id: 'u1', username: 'alice', display_name: '', email: '', platform_role: 'user', member_status: 'active', role_ids: ['role-owner'], roles: [{ role_id: 'role-owner', key: 'owner', name: 'Owner' }], joined_at: null },
        { user_id: 'u-bob', username: 'bob', display_name: '', email: '', platform_role: 'user', member_status: 'active', role_ids: [], roles: [], joined_at: null },
      ],
    })
    listOrganizationRoles.mockResolvedValue({
      org_id: 'org-1',
      roles: [{ role_id: 'role-owner', org_id: null, key: 'owner', name: 'Owner', description: '', is_system: true, scope: 'organization', permission_codes: [], assignment_count: 1 }],
    })
    updateOrganization.mockResolvedValue(ORG)

    renderPanel()

    fireEvent.click(await screen.findByText('成员'))
    // 当前属主带徽标，其他普通成员可被设为所有者
    await waitFor(() => expect(screen.getByText('bob')).toBeTruthy())
    expect(screen.getByText('属主')).toBeTruthy()
    fireEvent.click(screen.getByText('设为所有者'))
    await waitFor(() => expect(screen.getByText(/转移所有权/)).toBeTruthy())
    // 确认弹窗按钮与行内按钮同名，取弹窗内的（DOM 顺序靠后）
    const transferButtons = screen.getAllByRole('button', { name: '设为所有者' })
    fireEvent.click(transferButtons[transferButtons.length - 1])
    await waitFor(() => expect(updateOrganization).toHaveBeenCalledWith(
      'org-1', { owner_user_id: 'u-bob' },
    ))
  })

  it('超管编辑组织成员时可模糊搜索并添加用户', async () => {
    state.isSuperAdmin = true
    listOrganizations.mockResolvedValue({
      organizations: [ORG],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })
    listOrganizationUsers.mockResolvedValue({
      org_id: 'org-1',
      members: [{ user_id: 'u1', username: 'alice', display_name: '', email: '', platform_role: 'user', member_status: 'active', role_ids: ['role-owner'], roles: [{ role_id: 'role-owner', key: 'owner', name: 'Owner' }], joined_at: null }],
    })
    listOrganizationRoles.mockResolvedValue({
      org_id: 'org-1',
      roles: [{ role_id: 'role-member', org_id: 'org-1', key: 'member', name: 'Member', description: '', is_system: true, scope: 'organization', permission_codes: [], assignment_count: 0 }],
    })
    searchOrganizationCandidates.mockResolvedValue({
      users: [{ user_id: 'u-carol', username: 'carol', display_name: 'Carol', email: null }],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })
    addOrganizationUser.mockResolvedValue({
      user_id: 'u-carol', username: 'carol', platform_role: 'user',
      member_status: 'active', role_ids: [], roles: [], joined_at: null,
    })

    renderPanel()

    fireEvent.click(await screen.findByText('成员'))
    const input = await screen.findByPlaceholderText('搜索用户名、显示名或手机号')
    expect(screen.queryByRole('button', { name: '搜索' })).toBeNull()
    const addButton = screen.getByRole('button', { name: /添加成员/ })
    expect(addButton).toBeDisabled()

    fireEvent.change(input, { target: { value: 'car' } })
    await waitFor(() => expect(searchOrganizationCandidates).toHaveBeenLastCalledWith(
      'org-1',
      expect.objectContaining({ search: 'car' }),
    ), { timeout: 1500 })
    fireEvent.click(await screen.findByText('carol · Carol'))

    await waitFor(() => expect(addButton).not.toBeDisabled())
    fireEvent.click(addButton)
    await waitFor(() => expect(addOrganizationUser).toHaveBeenCalledWith(
      'org-1',
      { user_id: 'u-carol', role_ids: [] },
    ))
  })

  it('普通用户身份的组织所有者仅可按完整用户名或手机号精确搜索并添加成员', async () => {
    state.isSuperAdmin = false
    state.isAdmin = false
    getOrganization.mockResolvedValue(ORG)
    listOrganizationUsers.mockResolvedValue({
      org_id: 'org-1',
      members: [{ user_id: 'u1', username: 'alice', display_name: '', email: '', platform_role: 'user', member_status: 'active', role_ids: ['role-owner'], roles: [{ role_id: 'role-owner', key: 'owner', name: 'Owner' }], joined_at: null }],
    })
    listOrganizationRoles.mockResolvedValue({
      org_id: 'org-1',
      roles: [{ role_id: 'role-member', org_id: 'org-1', key: 'member', name: 'Member', description: '', is_system: true, scope: 'organization', permission_codes: [], assignment_count: 0 }],
    })
    searchOrganizationCandidates.mockResolvedValue({
      users: [{ user_id: 'u-carol', username: 'carol', display_name: 'Carol', email: null }],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })
    addOrganizationUser.mockResolvedValue({
      user_id: 'u-carol', username: 'carol', platform_role: 'user',
      member_status: 'active', role_ids: [], roles: [], joined_at: null,
    })

    renderPanel('org-1')

    fireEvent.click(await screen.findByRole('button', { name: /成员/ }))
    const input = await screen.findByPlaceholderText('输入完整用户名或手机号')
    const addButton = screen.getByRole('button', { name: /添加成员/ })
    expect(addButton).toBeDisabled()

    fireEvent.focus(input)
    expect(searchOrganizationCandidates).not.toHaveBeenCalled()
    fireEvent.change(input, { target: { value: '13800138000' } })
    expect(searchOrganizationCandidates).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: '搜索' }))
    await waitFor(() => expect(searchOrganizationCandidates).toHaveBeenCalledWith(
      'org-1',
      { page: 1, page_size: 20, exact: '13800138000' },
    ))
    fireEvent.click(await screen.findByText('carol · Carol'))

    await waitFor(() => expect(addButton).not.toBeDisabled())
    fireEvent.click(addButton)
    await waitFor(() => expect(addOrganizationUser).toHaveBeenCalledWith(
      'org-1',
      { user_id: 'u-carol', role_ids: [] },
    ))
  })
})
