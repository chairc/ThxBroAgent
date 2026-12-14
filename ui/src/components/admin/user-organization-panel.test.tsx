import { describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'

const state = vi.hoisted(() => ({
  isSuperAdmin: false,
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
  useUiFeatures: () => ({ subscription_plan: false }),
}))

const listOrganizations = vi.fn()

vi.mock('@/lib/api', () => ({
  adminApi: {
    listOrganizations: (...args: unknown[]) => listOrganizations(...args),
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
    // 只读查看入口保留
    expect(screen.getByText('成员')).toBeTruthy()
  })

  it('超管保留完整管理入口', async () => {
    state.isSuperAdmin = true
    listOrganizations.mockResolvedValue({
      organizations: [ORG],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })

    renderPanel()

    await waitFor(() => expect(screen.getByText('Design Center')).toBeTruthy())
    expect(screen.getByText('新建组织')).toBeTruthy()
    expect(screen.getByLabelText(/归档/)).toBeTruthy()
  })
})
