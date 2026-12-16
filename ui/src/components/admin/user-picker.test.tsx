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

import type { ComponentProps } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { UserPicker } from './user-picker'

const mocks = vi.hoisted(() => ({
  searchOrganizationCandidates: vi.fn(),
  listUsers: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/lib/api', () => ({
  adminApi: {
    searchOrganizationCandidates: mocks.searchOrganizationCandidates,
    listUsers: mocks.listUsers,
  },
}))

function renderPicker(props: ComponentProps<typeof UserPicker>) {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <UserPicker {...props} />
    </I18nProvider>,
  )
}

describe('UserPicker', () => {
  beforeEach(() => {
    mocks.searchOrganizationCandidates.mockReset()
    mocks.listUsers.mockReset()
  })

  it('组织精确模式聚焦与输入不拉取候选，点击搜索后按完整手机号精确查询', async () => {
    mocks.searchOrganizationCandidates.mockResolvedValue({
      users: [{ user_id: 'u1', username: 'alice', display_name: 'Alice', email: 'a@example.com' }],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })
    const onChange = vi.fn()

    renderPicker({ orgId: 'org-1', searchMode: 'exact', value: null, onChange })

    const input = screen.getByPlaceholderText('输入完整用户名或手机号')
    fireEvent.focus(input)
    expect(mocks.searchOrganizationCandidates).not.toHaveBeenCalled()

    fireEvent.change(input, { target: { value: '13800138000' } })
    expect(mocks.searchOrganizationCandidates).not.toHaveBeenCalled()
    expect(screen.queryByText('alice')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: '搜索' }))

    await waitFor(() => expect(mocks.searchOrganizationCandidates).toHaveBeenCalledWith(
      'org-1',
      { page: 1, page_size: 20, exact: '13800138000' },
    ))
    expect(await screen.findByText('alice · Alice')).toBeInTheDocument()
  })

  it('组织精确模式支持按完整用户名搜索并回填用户', async () => {
    mocks.searchOrganizationCandidates.mockResolvedValue({
      users: [{ user_id: 'u1', username: 'alice', display_name: 'Alice', email: null }],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })
    const onChange = vi.fn()

    renderPicker({ orgId: 'org-1', searchMode: 'exact', value: null, onChange })

    const input = screen.getByPlaceholderText('输入完整用户名或手机号')
    fireEvent.change(input, { target: { value: 'alice' } })
    fireEvent.click(screen.getByRole('button', { name: '搜索' }))

    await waitFor(() => expect(mocks.searchOrganizationCandidates).toHaveBeenCalledWith(
      'org-1',
      { page: 1, page_size: 20, exact: 'alice' },
    ))
    fireEvent.click(await screen.findByText('alice · Alice'))

    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({
      user_id: 'u1',
      username: 'alice',
    }))
  })

  it('组织精确模式输入为空时搜索按钮禁用', () => {
    renderPicker({ orgId: 'org-1', searchMode: 'exact', value: null, onChange: vi.fn() })

    expect(screen.getByRole('button', { name: '搜索' })).toBeDisabled()
  })

  it('组织模糊模式（平台管理员/超管）按关键词搜索候选用户', async () => {
    mocks.searchOrganizationCandidates.mockResolvedValue({
      users: [{ user_id: 'u1', username: 'alice', display_name: null, email: null }],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })

    renderPicker({ orgId: 'org-1', searchMode: 'fuzzy', value: null, onChange: vi.fn() })

    const input = screen.getByPlaceholderText('搜索用户名、显示名或手机号')
    expect(screen.queryByRole('button', { name: '搜索' })).toBeNull()
    fireEvent.focus(input)
    await waitFor(() => expect(mocks.searchOrganizationCandidates).toHaveBeenCalledTimes(1))

    fireEvent.change(input, { target: { value: 'ali' } })
    await waitFor(() => expect(mocks.searchOrganizationCandidates).toHaveBeenLastCalledWith(
      'org-1',
      expect.objectContaining({ search: 'ali' }),
    ), { timeout: 1500 })
    expect(await screen.findByText('alice')).toBeInTheDocument()
  })

  it('平台模式保持原有聚焦即加载用户列表', async () => {
    mocks.listUsers.mockResolvedValue({
      users: [{ user_id: 'u2', username: 'bob', phone: '13900139000', role: 'user', is_active: true }],
      pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
    })

    renderPicker({ value: null, onChange: vi.fn(), role: 'user' })

    const input = screen.getByPlaceholderText('搜索用户名、显示名或手机号')
    expect(screen.queryByRole('button', { name: '搜索' })).toBeNull()
    fireEvent.focus(input)

    await waitFor(() => expect(mocks.listUsers).toHaveBeenCalledWith(expect.objectContaining({
      page: 1,
      page_size: 20,
      role: 'user',
    })))
    expect(await screen.findByText('bob')).toBeInTheDocument()
  })
})
