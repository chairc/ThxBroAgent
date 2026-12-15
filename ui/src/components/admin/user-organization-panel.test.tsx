import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'

const state = vi.hoisted(() => ({
  isSuperAdmin: false,
  subscriptionPlan: false,
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
  usePathname: () => '/admin',
  useSearchParams: () => new URLSearchParams('tab=users&view=organizations'),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    isSuperAdmin: state.isSuperAdmin,
    isAdmin: true,
    isOrgManager: false,
    can: (code: string) => state.isSuperAdmin || code === 'page.admin.organizations',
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

function renderPanel() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <UserOrganizationPanel />
    </I18nProvider>,
  )
}

describe('UserOrganizationPanel（平台管理员只读）', () => {
  beforeEach(() => {
    state.isSuperAdmin = false
    state.subscriptionPlan = false
    ;[
      listOrganizations, deleteOrganization, listUsers, listOrganizationUsers,
      listOrganizationRoles, updateOrganization, assignOrganizationSubscription, listPlans,
    ].forEach((fn) => fn.mockReset())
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

  it('编辑组织弹窗提交标识、名称与描述', async () => {
    state.isSuperAdmin = true
    state.subscriptionPlan = false
    listOrganizations.mockResolvedValue({
      organizations: [ORG],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })
    updateOrganization.mockResolvedValue(ORG)

    renderPanel()

    fireEvent.click(await screen.findByLabelText('编辑组织'))
    const slugInput = await screen.findByLabelText('标识（slug）')
    fireEvent.change(slugInput, { target: { value: 'design-center' } })
    fireEvent.change(screen.getByLabelText('名称'), { target: { value: 'Design Center HQ' } })
    fireEvent.change(screen.getByLabelText('描述'), { target: { value: 'Headquarters' } })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(updateOrganization).toHaveBeenCalledWith('org-1', {
      slug: 'design-center',
      name: 'Design Center HQ',
      description: 'Headquarters',
    }))
    // 订阅开关关闭时不提交计划变更
    expect(assignOrganizationSubscription).not.toHaveBeenCalled()
  })

  it('编辑组织弹窗在校验失败时提示且不提交', async () => {
    state.isSuperAdmin = true
    state.subscriptionPlan = false
    listOrganizations.mockResolvedValue({
      organizations: [ORG],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })

    renderPanel()

    fireEvent.click(await screen.findByLabelText('编辑组织'))
    fireEvent.change(await screen.findByLabelText('标识（slug）'), {
      target: { value: 'Bad Slug!' },
    })
    fireEvent.change(screen.getByLabelText('名称'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(screen.getByText(/小写字母、数字与连字符/)).toBeTruthy())
    expect(updateOrganization).not.toHaveBeenCalled()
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
})
