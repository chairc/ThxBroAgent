import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { UserPermissionPanel } from './user-permission-panel'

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
  useAuth: () => ({ can: () => true }),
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

function renderPanel() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <UserPermissionPanel />
    </I18nProvider>,
  )
}

describe('UserPermissionPanel', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((fn) => fn.mockReset())
    mocks.listPermissions.mockResolvedValue({
      permissions: [PERMISSION],
      categories: { organization: [PERMISSION] },
    })
    mocks.listRoles.mockResolvedValue({ roles: [PLATFORM_ADMIN_ROLE] })
    mocks.updateRole.mockResolvedValue({})
  })

  it('按作用面分组展示权限码', async () => {
    renderPanel()

    expect(await screen.findByText('组织管理')).toBeInTheDocument()
    expect(screen.getByText('org.read')).toBeInTheDocument()
  })

  it('平台管理员角色可在权限管理中勾选并保存', async () => {
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: /分配权限/ }))

    const checkbox = await screen.findByRole('checkbox')
    await waitFor(() => expect(checkbox).not.toBeDisabled())
    fireEvent.click(checkbox)
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.updateRole).toHaveBeenCalled())
    expect(mocks.updateRole).toHaveBeenCalledWith(
      PLATFORM_ADMIN_ROLE.role_id,
      { permission_codes: [PERMISSION.code] },
    )
  })
})
