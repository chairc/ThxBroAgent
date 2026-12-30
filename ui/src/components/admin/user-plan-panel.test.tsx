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
import { UserPlanPanel } from './user-plan-panel'

const mocks = vi.hoisted(() => ({
  listPlans: vi.fn(),
  updatePlan: vi.fn(),
  deletePlan: vi.fn(),
  createPlan: vi.fn(),
  grantPlanCredits: vi.fn(),
  listPlanCredits: vi.fn(),
  adjustCredits: vi.fn(),
  getCreditPricing: vi.fn(),
  updateCreditPricing: vi.fn(),
  assignUserSubscription: vi.fn(),
  assignOrganizationSubscription: vi.fn(),
  listUsers: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))
vi.mock('@/lib/api', () => ({ adminApi: mocks }))
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

function renderPanel() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <UserPlanPanel />
    </I18nProvider>,
  )
}

async function openEditDialog() {
  const name = await screen.findByText('专业版')
  fireEvent.click(name.closest('button')!)
  return screen.findByRole('dialog')
}

describe('UserPlanPanel', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((fn) => fn.mockReset())
    mocks.listPlans.mockResolvedValue({
      plans: [{
        key: 'pro',
        name: 'Pro',
        rank: 10,
        description: 'For professional users',
        is_default: false,
        is_public: true,
        status: 'active',
        scope: 'personal',
        entitlements: { 'storage.bytes': 2147483648, 'models.tier': 'standard' },
      }],
    })
    mocks.updatePlan.mockResolvedValue({})
    mocks.deletePlan.mockResolvedValue(undefined)
  })

  it('卡片展示名称、描述与权益，点击打开编辑弹窗并提交全部配置', async () => {
    renderPanel()
    expect(await screen.findByText('专业版')).toBeTruthy()
    expect(screen.getByText('面向专业用户')).toBeTruthy()
    expect(screen.getByText('存储容量')).toBeTruthy()
    expect(screen.getByText('2 GB')).toBeTruthy()
    expect(screen.getByText('标准')).toBeTruthy()
    expect(screen.queryByLabelText('存储容量')).toBeNull()

    const dialog = await openEditDialog()
    const storageInput = within(dialog).getByLabelText('存储容量')
    expect(storageInput).toHaveValue(2)
    fireEvent.change(storageInput, { target: { value: '3' } })
    fireEvent.change(within(dialog).getByLabelText('计划描述'), {
      target: { value: 'Updated description' },
    })
    fireEvent.change(within(dialog).getByLabelText('档位排序'), { target: { value: '25' } })
    expect(within(dialog).getByLabelText('模型档位')).toBeTruthy()
    fireEvent.click(within(dialog).getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.updatePlan).toHaveBeenCalled())
    const [planKey, payload] = mocks.updatePlan.mock.calls[0]
    expect(planKey).toBe('pro')
    expect(payload).toMatchObject({
      name: 'Pro',
      description: 'Updated description',
      rank: 25,
      scope: 'personal',
    })
    expect(payload.entitlements).toMatchObject({
      'storage.bytes': 3221225472,
      'models.tier': 'standard',
    })
  })

  it('按类别筛选计划列表', async () => {
    renderPanel()
    await screen.findByText('专业版')
    fireEvent.click(screen.getAllByRole('button', { name: '个人套餐' })[0])
    expect(screen.getByText('专业版')).toBeTruthy()
    fireEvent.click(screen.getAllByRole('button', { name: '组织套餐' })[0])
    expect(screen.queryByText('专业版')).toBeNull()
  })

  it('卡片展示默认标记与计划类别', async () => {
    mocks.listPlans.mockResolvedValue({
      plans: [{
        key: 'pro',
        name: 'Pro',
        rank: 10,
        description: 'For individual professionals',
        is_default: true,
        is_public: true,
        status: 'active',
        scope: 'organization',
        entitlements: {},
      }],
    })
    renderPanel()
    await screen.findByText('专业版')
    expect(screen.getByText('默认')).toBeTruthy()
    expect(screen.getAllByText('组织套餐').length).toBeGreaterThanOrEqual(2)
  })

  it('编辑弹窗展示计划已有的 credits 权益字段', async () => {
    mocks.listPlans.mockResolvedValue({
      plans: [{
        key: 'signup',
        name: 'Signup Gift',
        rank: 0,
        description: '',
        is_default: false,
        is_public: false,
        status: 'active',
        scope: 'personal',
        entitlements: { 'credits.signup_grant': 2000, 'credits.signup_valid_days': 30 },
      }],
    })
    renderPanel()
    fireEvent.click((await screen.findByText('注册赠送')).closest('button')!)
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByLabelText('新账户赠送积分数')).toHaveValue('2000')
    expect(within(dialog).getByLabelText('赠送积分有效期（天）')).toHaveValue('30')
  })

  it('编辑弹窗可添加与删除权益条目', async () => {
    renderPanel()
    const dialog = await openEditDialog()
    fireEvent.click(within(dialog).getAllByRole('button', { name: '移除权益' })[0])
    expect(within(dialog).queryByLabelText('存储容量')).toBeNull()

    fireEvent.click(within(dialog).getByRole('button', { name: '添加权益' }))
    fireEvent.click(screen.getByText('并发会话数'))
    expect(within(dialog).getByLabelText('并发会话数')).toHaveValue('1')

    fireEvent.click(within(dialog).getByRole('button', { name: '保存' }))
    await waitFor(() => expect(mocks.updatePlan).toHaveBeenCalled())
    expect(mocks.updatePlan.mock.calls[0][1].entitlements).toEqual({
      'models.tier': 'standard',
      'sessions.concurrent': 1,
    })
  })

  it('新建计划可配置并提交权益', async () => {
    mocks.createPlan.mockResolvedValue({})
    renderPanel()
    await screen.findByText('专业版')
    fireEvent.click(screen.getByRole('button', { name: '新建计划' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText('计划名称'), { target: { value: 'Team' } })
    fireEvent.click(within(dialog).getByRole('button', { name: '创建' }))

    await waitFor(() => expect(mocks.createPlan).toHaveBeenCalled())
    expect(mocks.createPlan.mock.calls[0][0]).toMatchObject({
      name: 'Team',
      scope: 'personal',
      entitlements: {
        'storage.bytes': 2147483648,
        'models.tier': 'basic',
        'sessions.concurrent': 1,
        'bots.max': 3,
        'mcp.platform_servers.max': 1,
        'credits.monthly': 0,
        'credits.period_days': 0,
        'credits.token_rate': 1000,
        'credits.signup_grant': 0,
        'credits.signup_valid_days': 30,
      },
    })
  })

  it('删除计划前弹出确认并调用删除接口', async () => {
    renderPanel()
    await screen.findByText('专业版')
    fireEvent.click(screen.getByRole('button', { name: '删除' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('确定删除套餐「专业版」吗？该操作不可恢复。')).toBeTruthy()
    fireEvent.click(within(dialog).getByRole('button', { name: '删除' }))

    await waitFor(() => expect(mocks.deletePlan).toHaveBeenCalledWith('pro'))
  })

  it('关闭编辑弹窗后再次打开按计划原始值重置表单', async () => {
    renderPanel()
    const dialog = await openEditDialog()
    fireEvent.change(within(dialog).getByLabelText('计划名称'), { target: { value: 'Changed' } })
    fireEvent.click(within(dialog).getByRole('button', { name: '取消' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())

    const reopened = await openEditDialog()
    expect(within(reopened).getByLabelText('计划名称')).toHaveValue('Pro')
    expect(within(reopened).getByLabelText('计划描述')).toHaveValue('For professional users')
  })

  it('编辑后新建计划使用空表单初始值', async () => {
    mocks.createPlan.mockResolvedValue({})
    renderPanel()
    const dialog = await openEditDialog()
    fireEvent.change(within(dialog).getByLabelText('计划名称'), { target: { value: 'Changed' } })
    fireEvent.click(within(dialog).getByRole('button', { name: '取消' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())

    fireEvent.click(screen.getByRole('button', { name: '新建计划' }))
    const createDialog = await screen.findByRole('dialog')
    expect(within(createDialog).getByLabelText('计划名称')).toHaveValue('')
    expect(within(createDialog).getByLabelText('档位排序')).toHaveValue(0)
  })

  it('分配订阅空关键词不请求用户且清空后隐藏旧结果', async () => {
    mocks.listUsers.mockResolvedValue({
      users: [{ user_id: 'u1', username: 'alice', phone: '', role: 'user', is_active: true }],
      pagination: { page: 1, page_size: 10, total: 1, total_pages: 1 },
    })
    renderPanel()
    await screen.findByText('专业版')
    fireEvent.click(screen.getByRole('button', { name: '分配订阅' }))
    const dialog = await screen.findByRole('dialog')
    const input = within(dialog).getByLabelText('分配目标')

    // 空关键词不触发搜索, 也不渲染无结果提示
    expect(mocks.listUsers).not.toHaveBeenCalled()
    expect(within(dialog).queryByText('未找到匹配用户')).toBeNull()

    fireEvent.change(input, { target: { value: 'ali' } })
    expect(await within(dialog).findByText('alice')).toBeTruthy()
    expect(mocks.listUsers).toHaveBeenCalledWith({ search: 'ali', page: 1, page_size: 10 })

    fireEvent.change(input, { target: { value: '' } })
    expect(within(dialog).queryByText('alice')).toBeNull()
    expect(within(dialog).queryByText('未找到匹配用户')).toBeNull()
    expect(mocks.listUsers).toHaveBeenCalledTimes(1)
  })
})
