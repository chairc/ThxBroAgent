import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { UserRolePanel } from './user-role-panel'

const auth = vi.hoisted(() => ({ can: vi.fn(() => true) }))

const mocks = vi.hoisted(() => ({
  listOrganizations: vi.fn(),
  listPermissions: vi.fn(),
  listRoles: vi.fn(),
  updateRole: vi.fn(),
  createRole: vi.fn(),
  deleteRole: vi.fn(),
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

function renderPanel(orgId?: string) {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <UserRolePanel orgId={orgId} />
    </I18nProvider>,
  )
}

const ORG_CATALOG = {
  permissions: [
    { code: 'org.read', resource: 'org', action: 'read', category: 'organization', surface: 'organization', name: 'View', description: '', is_builtin: true },
    { code: 'asset.skill.write', resource: 'asset.skill', action: 'write', category: 'asset', surface: 'business', name: 'Edit', description: '', is_builtin: true },
  ],
  categories: {
    organization: [
      { code: 'org.read', resource: 'org', action: 'read', category: 'organization', surface: 'organization', name: 'View', description: '', is_builtin: true },
    ],
    asset: [
      { code: 'asset.skill.write', resource: 'asset.skill', action: 'write', category: 'asset', surface: 'business', name: 'Edit', description: '', is_builtin: true },
    ],
  },
}

const OWNER_ROLE = {
  role_id: 'role-owner',
  org_id: null,
  key: 'owner',
  name: 'Owner',
  description: '',
  is_system: true,
  scope: 'organization' as const,
  permission_codes: ['org.read'],
  assignment_count: 1,
}

describe('UserRolePanel', () => {
  beforeEach(() => {
    auth.can.mockReset()
    auth.can.mockReturnValue(true)
    Object.values(mocks).forEach((fn) => fn.mockReset())
    mocks.listOrganizations.mockResolvedValue({
      organizations: [{
        org_id: 'org-1',
        slug: 'design',
        name: 'Design',
        description: '',
        owner_user_id: 'u1',
        status: 'active',
        member_count: 1,
      }],
      pagination: { page: 1, page_size: 100, total: 1, total_pages: 1 },
    })
    mocks.listPermissions.mockResolvedValue({
      permissions: [
        { code: 'org.read', resource: 'org', action: 'read', category: 'organization', name: 'View', description: '', is_builtin: true },
        { code: 'asset.skill.write', resource: 'asset.skill', action: 'write', category: 'asset', name: 'Edit', description: '', is_builtin: true },
      ],
      categories: {
        organization: [
          { code: 'org.read', resource: 'org', action: 'read', category: 'organization', name: 'View', description: '', is_builtin: true },
        ],
        asset: [
          { code: 'asset.skill.write', resource: 'asset.skill', action: 'write', category: 'asset', name: 'Edit', description: '', is_builtin: true },
        ],
      },
    })
    mocks.listRoles.mockResolvedValue({
      roles: [{
        role_id: 'role-1',
        org_id: null,
        key: 'custom-role',
        name: 'Custom Role',
        description: '',
        is_system: false,
        scope: 'platform',
        permission_codes: ['org.read'],
        assignment_count: 0,
      }],
    })
    mocks.updateRole.mockResolvedValue({})
    mocks.listOrganizationPermissions.mockResolvedValue(ORG_CATALOG)
    mocks.listOrganizationRoles.mockResolvedValue({ roles: [OWNER_ROLE] })
    mocks.updateOrganizationRole.mockResolvedValue(OWNER_ROLE)
  })

  it('缺少 admin.roles.read 时提示无权限且不请求角色与权限目录', async () => {
    auth.can.mockImplementation((code: string) => code === 'page.admin.roles')
    renderPanel()

    expect(await screen.findByText('您没有查看角色的权限。')).toBeInTheDocument()
    expect(mocks.listRoles).not.toHaveBeenCalled()
    expect(mocks.listPermissions).not.toHaveBeenCalled()
  })

  it('勾选权限后保存会全量提交权限码', async () => {
    renderPanel()

    const checkbox = await screen.findByRole('checkbox', { name: /asset\.skill\.write/ })
    fireEvent.click(checkbox)
    const saveButton = screen.getByRole('button', { name: '保存' })
    await waitFor(() => expect(saveButton).not.toBeDisabled())
    fireEvent.click(saveButton)

    await waitFor(() => expect(mocks.updateRole).toHaveBeenCalled())
    const [, payload] = mocks.updateRole.mock.calls[0]
    expect(payload.permission_codes).toEqual(['org.read', 'asset.skill.write'])
  })

  it('组织内置 owner 角色可配置权限，名称仍只读', async () => {
    renderPanel('org-1')

    const checkbox = await screen.findByRole('checkbox', { name: /asset\.skill\.write/ })
    await waitFor(() => expect(checkbox).not.toBeDisabled())
    expect(screen.getByLabelText('名称')).toBeDisabled()
    expect(screen.getByText('内置角色名称只读，权限可配置。')).toBeInTheDocument()

    fireEvent.click(checkbox)
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.updateOrganizationRole).toHaveBeenCalledWith(
      'org-1',
      OWNER_ROLE.role_id,
      { permission_codes: ['org.read', 'asset.skill.write'] },
    ))
  })
})
