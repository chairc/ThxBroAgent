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
import { render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import type { AdminUser } from '@/lib/api/types'
import { UserManagement } from './user-management'

const auth = vi.hoisted(() => ({ can: vi.fn(() => true) }))

const api = vi.hoisted(() => ({
  listUsers: vi.fn(),
  listRoles: vi.fn(),
  listPendingDeletions: vi.fn(),
}))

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

vi.mock('@/lib/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api')>()
  return {
    ...actual,
    adminApi: {
      ...actual.adminApi,
      listUsers: api.listUsers,
      listRoles: api.listRoles,
      listPendingDeletions: api.listPendingDeletions,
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
})
