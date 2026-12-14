import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { UserRolePanel } from './user-role-panel'

const mocks = vi.hoisted(() => ({
  listOrganizations: vi.fn(),
  listPermissions: vi.fn(),
  listRoles: vi.fn(),
  updateRole: vi.fn(),
  createRole: vi.fn(),
  deleteRole: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))
vi.mock('@/lib/api', () => ({ adminApi: mocks }))
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))
vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: () => true }),
}))

function renderPanel() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <UserRolePanel />
    </I18nProvider>,
  )
}

describe('UserRolePanel', () => {
  beforeEach(() => {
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
})
