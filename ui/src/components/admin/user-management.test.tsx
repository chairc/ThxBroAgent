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

import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within, fireEvent } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import type { AdminUser } from '@/lib/api/types'
import { UserManagement } from './user-management'

const auth = vi.hoisted(() => ({ can: vi.fn(() => true) }))

const api = vi.hoisted(() => ({
  listUsers: vi.fn(),
  listRoles: vi.fn(),
  listPendingDeletions: vi.fn(),
  cancelUserSubscription: vi.fn(),
}))

const features = vi.hoisted(() => ({ subscription_plan: true }))

const state = vi.hoisted(() => ({
  role: 'admin' as 'admin' | 'super_admin',
  isSuperAdmin: false,
  users: [] as AdminUser[],
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
  usePathname: () => '/admin',
  useSearchParams: () => new URLSearchParams(),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    user: { user_id: state.role === 'admin' ? 'a1' : 's1', username: 'viewer', role: state.role },
    isSuperAdmin: state.isSuperAdmin,
    can: auth.can,
  }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: false }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => features,
}))

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

vi.mock('@/lib/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api')>()
  return {
    ...actual,
    adminApi: {
      ...actual.adminApi,
      listUsers: api.listUsers,
      listRoles: api.listRoles,
      listPendingDeletions: api.listPendingDeletions,
      cancelUserSubscription: api.cancelUserSubscription,
    },
  }
})

function renderManagement() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <UserManagement mcpServers={[]} a2aServers={[]} />
    </I18nProvider>,
  )
}

describe('UserManagement 会话查看入口', () => {
  beforeAll(() => {
    Element.prototype.scrollTo = () => {}
  })

  beforeEach(() => {
    state.role = 'admin'
    state.isSuperAdmin = false
    features.subscription_plan = true
    state.users = [
      { user_id: 's1', username: 'root', phone: '', role: 'super_admin', is_active: true },
      { user_id: 'u2', username: 'alice', phone: '', role: 'user', is_active: true },
    ]
    auth.can.mockReset()
    auth.can.mockReturnValue(true)
    Object.values(api).forEach((fn) => fn.mockReset())
    api.listUsers.mockImplementation(async () => ({
      users: state.users,
      pagination: { page: 1, page_size: 20, total: state.users.length, total_pages: 1 },
    }))
    api.listRoles.mockResolvedValue({ roles: [] })
    api.listPendingDeletions.mockResolvedValue({ users: [] })
    api.cancelUserSubscription.mockResolvedValue({
      subject_type: 'user',
      subject_id: 'u1',
      plan_key: 'plan-uuid-1',
      plan_name: 'Enterprise',
      status: 'canceled',
      canceled_at: '2026-12-21T00:00:00Z',
      expired_grants: 1,
    })
  })

  it('缺少 admin.users.read 时提示无权限且不请求用户列表', async () => {
    auth.can.mockImplementation((code: string) => code === 'page.admin.users')
    renderManagement()

    expect(await screen.findByText('您没有查看平台用户的权限。')).toBeInTheDocument()
    expect(api.listUsers).not.toHaveBeenCalled()
  })

  it('平台管理员持 admin.users.write 时可编辑与删除普通用户，受保护超管行不可操作', async () => {
    renderManagement()

    await waitFor(() => expect(screen.getByText('alice')).toBeTruthy())
    expect(screen.getAllByTitle('编辑基本信息')).toHaveLength(1)
    expect(screen.getAllByTitle('删除用户')).toHaveLength(1)
  })

  it('平台管理员视角对超管行隐藏查看会话入口，其他用户保留', async () => {
    renderManagement()

    await waitFor(() => expect(screen.getByText('root')).toBeTruthy())
    expect(screen.getByText('alice')).toBeTruthy()
    expect(screen.getAllByTitle('查看会话(本平台用户)')).toHaveLength(1)
  })

  it('超管视角保留所有用户的查看会话入口', async () => {
    state.role = 'super_admin'
    state.isSuperAdmin = true
    renderManagement()

    await waitFor(() => expect(screen.getByText('root')).toBeTruthy())
    expect(screen.getAllByTitle('查看会话')).toHaveLength(2)
  })

  it('用户列表展示套餐名称，缺失时回退计划标识', async () => {
    state.users = [
      {
        user_id: 'u1', username: 'alice', phone: '', role: 'user', is_active: true,
        plan_key: 'plan-uuid-1', plan_name: 'Enterprise',
      },
      {
        user_id: 'u2', username: 'bob', phone: '', role: 'user', is_active: true,
        plan_key: 'plan-uuid-2',
      },
    ]
    renderManagement()

    await waitFor(() => expect(screen.getByText('Enterprise')).toBeTruthy())
    expect(screen.getByText('plan-uuid-2')).toBeTruthy()
    expect(screen.queryByText('plan-uuid-1')).toBeNull()
  })

  it('新增独立套餐信息列，标签不截断不换行且列宽自适应', async () => {
    state.users = [
      {
        user_id: 'u1', username: 'alice', phone: '', role: 'user', is_active: true,
        plan_key: 'plan-uuid-1', plan_name: 'Enterprise Plus Plan',
      },
      { user_id: 's1', username: 'root', phone: '', role: 'super_admin', is_active: true },
    ]
    renderManagement()

    const enterpriseBadge = await screen.findByText('Enterprise Plus Plan')
    expect(screen.getByText('套餐信息')).toBeTruthy()
    // 套餐标签自身与所在单元格均不允许截断/换行
    const badge = enterpriseBadge.closest('span') ?? enterpriseBadge
    expect(badge.className).toContain('whitespace-nowrap')
    expect(badge.className).not.toContain('truncate')
    const cell = enterpriseBadge.closest('td')
    expect(cell?.className).toContain('whitespace-nowrap')
    // 原生表格共享列宽：自适应列宽 + 最小宽度，表头与各行单元格数量一致
    const table = enterpriseBadge.closest('table')
    expect(table?.className).toContain('table-auto')
    expect(table?.className).toContain('min-w-[1120px]')
    const headerCells = Array.from(table!.querySelectorAll('thead th'))
    const planHeaderIndex = headerCells.findIndex((th) => th.textContent?.includes('套餐信息'))
    expect(planHeaderIndex).toBeGreaterThanOrEqual(0)
    const planCellIndex = Array.from(cell!.parentElement!.children).indexOf(cell!)
    expect(planCellIndex).toBe(planHeaderIndex)
    for (const row of Array.from(table!.querySelectorAll('tbody tr'))) {
      expect(row.querySelectorAll('td')).toHaveLength(headerCells.length)
    }
    // 超管无套餐时展示豁免标记
    expect(screen.getByText('套餐豁免')).toBeTruthy()
  })

  it('受保护账户与普通用户混排时列仍与表头对齐', async () => {
    state.role = 'super_admin'
    state.isSuperAdmin = true
    state.users = [
      { user_id: 's1', username: 'root', phone: '', role: 'super_admin', is_active: true },
      {
        user_id: 'u1', username: 'alice', phone: '13800000000', role: 'user', is_active: true,
        plan_key: 'plan-uuid-1', plan_name: 'Enterprise',
      },
    ]
    renderManagement()

    await waitFor(() => expect(screen.getByText('root')).toBeTruthy())
    expect(screen.getByText('(受保护)')).toBeTruthy()
    const table = document.querySelector('table')!
    const headerCells = table.querySelectorAll('thead th')
    const rows = Array.from(table.querySelectorAll('tbody tr'))
    expect(rows).toHaveLength(2)
    rows.forEach((row) => {
      expect(row.querySelectorAll('td')).toHaveLength(headerCells.length)
    })
    const planHeaderIndex = Array.from(headerCells).findIndex(
      (th) => th.textContent?.trim() === '套餐信息',
    )
    const alicePlanCell = screen.getByText('Enterprise').closest('td')!
    expect(Array.from(alicePlanCell.parentElement!.children).indexOf(alicePlanCell)).toBe(planHeaderIndex)
  })

  it('编辑弹窗套餐信息区：确认弹窗提示风险并调用取消套餐接口后刷新', async () => {
    state.users = [
      {
        user_id: 'u1', username: 'alice', phone: '', role: 'user', is_active: true,
        plan_key: 'plan-uuid-1', plan_name: 'Enterprise',
      },
    ]
    renderManagement()

    await waitFor(() => expect(screen.getByText('alice')).toBeTruthy())
    fireEvent.click(screen.getByTitle('编辑基本信息'))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('套餐信息')).toBeTruthy()
    expect(within(dialog).getByText('Enterprise')).toBeTruthy()

    fireEvent.click(within(dialog).getByRole('button', { name: '取消套餐' }))
    // 二次确认弹窗明确展示风险与影响范围
    const confirmTitle = await screen.findByText('取消套餐', { selector: '[data-slot="dialog-title"]' })
    expect(confirmTitle).toBeTruthy()
    expect(screen.getByText(/取消后订阅立即失效、有效期截止到当前时间、剩余周期额度作废且不可恢复/)).toBeTruthy()
    expect(api.cancelUserSubscription).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: '确认取消' }))
    await waitFor(() => expect(api.cancelUserSubscription).toHaveBeenCalledWith('u1'))
    await waitFor(() => expect(api.listUsers.mock.calls.length).toBeGreaterThanOrEqual(2))
  })

  it('缺少 billing.plan.manage 时不展示取消套餐按钮', async () => {
    state.users = [
      {
        user_id: 'u1', username: 'alice', phone: '', role: 'user', is_active: true,
        plan_key: 'plan-uuid-1', plan_name: 'Enterprise',
      },
    ]
    auth.can.mockImplementation((code: string) => code !== 'billing.plan.manage')
    renderManagement()

    await waitFor(() => expect(screen.getByText('alice')).toBeTruthy())
    fireEvent.click(screen.getByTitle('编辑基本信息'))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Enterprise')).toBeTruthy()
    expect(within(dialog).queryByRole('button', { name: '取消套餐' })).toBeNull()
  })

  it('订阅计划开关关闭时不展示取消套餐按钮', async () => {
    features.subscription_plan = false
    state.users = [
      {
        user_id: 'u1', username: 'alice', phone: '', role: 'user', is_active: true,
        plan_key: 'plan-uuid-1', plan_name: 'Enterprise',
      },
    ]
    renderManagement()

    await waitFor(() => expect(screen.getByText('alice')).toBeTruthy())
    fireEvent.click(screen.getByTitle('编辑基本信息'))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).queryByRole('button', { name: '取消套餐' })).toBeNull()
  })

  it('缺少 admin.roles.read 时不请求角色表并回退内置角色名', async () => {
    auth.can.mockImplementation((code: string) => code !== 'admin.roles.read')
    state.users = [
      { user_id: 'u2', username: 'alice', phone: '', role: 'user', is_active: true },
    ]
    renderManagement()

    await waitFor(() => expect(screen.getByText('alice')).toBeTruthy())
    expect(api.listRoles).not.toHaveBeenCalled()
    expect(screen.getAllByText('普通用户').length).toBeGreaterThan(0)
  })

  it('有 admin.roles.read 时以角色表名称替换内置角色名', async () => {
    api.listRoles.mockResolvedValue({
      roles: [{ key: 'user', name: 'Member Custom' }],
    })
    state.users = [
      { user_id: 'u2', username: 'alice', phone: '', role: 'user', is_active: true },
    ]
    renderManagement()

    expect(await screen.findByText('Member Custom')).toBeTruthy()
    expect(screen.queryByText('普通用户')).toBeNull()
  })
})
