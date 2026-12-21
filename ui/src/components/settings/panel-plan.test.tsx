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
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { PanelPlan } from './panel-plan'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))

const mocks = vi.hoisted(() => ({
  getSummary: vi.fn(),
  getLedger: vi.fn(),
  getUsage: vi.fn(),
  listPlans: vi.fn(),
  recharge: vi.fn(),
  upgrade: vi.fn(),
}))

const toastMock = vi.hoisted(() => ({
  success: vi.fn(),
  error: vi.fn(),
  message: vi.fn(),
}))

vi.mock('@/lib/api', () => ({ subscriptionApi: mocks }))
vi.mock('sonner', () => ({ toast: toastMock }))

function renderPanel() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <PanelPlan />
    </I18nProvider>,
  )
}

describe('PanelPlan', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((fn) => fn.mockReset())
    Object.values(toastMock).forEach((fn) => fn.mockReset())
    mocks.upgrade.mockResolvedValue({
      plan_key: 'p-max',
      plan_name: 'Max',
      scope: 'personal',
      subscription_status: 'active',
      effective_at: '2026-12-18T00:00:00Z',
      effective_until: '2027-01-17T00:00:00Z',
    })
    mocks.recharge.mockResolvedValue({
      grant_id: 'g1',
      amount: 50,
      balance_after: 1850,
      remaining: 1850,
      payment_channel: 'internal',
      status: 'completed',
    })
    mocks.getSummary.mockResolvedValue({
      sources: [{
        source: 'personal',
        label: 'Pro',
        plan_key: 'pro',
        plan_name: 'Pro',
        status: 'active',
        granted: 2000,
        consumed: 200,
        remaining: 1800,
        period_start: '2026-12-01T00:00:00Z',
        period_end: '2027-01-01T00:00:00Z',
        valid_until: '2027-01-01T00:00:00Z',
      }],
      total_granted: 2000,
      total_consumed: 200,
      total_remaining: 1800,
      can_chat: true,
      block_reason: null,
      subscription_status: 'active',
      effective_until: '2027-01-01T00:00:00Z',
      period_start: '2026-12-01T00:00:00Z',
      period_end: '2027-01-01T00:00:00Z',
    })
    mocks.getLedger.mockResolvedValue({
      items: [{
        direction: 'grant',
        amount: 2000,
        reason: 'plan_cycle',
        plan_key: 'pro',
        created_at: '2026-12-01T00:00:00Z',
      }],
      total: 1,
      page: 1,
      page_size: 20,
    })
    mocks.listPlans.mockResolvedValue({ plans: [] })
  })

  it('升级套餐：仅展示更高档位候选，选择后提交并刷新数据', async () => {
    mocks.listPlans.mockResolvedValue({
      plans: [
        { key: 'p-team', name: 'TeamPlan', description: 'Lower', rank: 0, scope: 'personal', entitlements: {} },
        { key: 'pro', name: 'Pro', description: '', rank: 1, scope: 'personal', entitlements: {} },
        { key: 'p-max', name: 'MaxPlan', description: 'Highest', rank: 2, scope: 'personal', entitlements: {} },
      ],
    })
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: '升级套餐' }))
    expect(await screen.findByText('MaxPlan')).toBeTruthy()
    expect(screen.queryByText('TeamPlan')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: '选择' }))

    await waitFor(() => expect(mocks.upgrade).toHaveBeenCalledWith('p-max'))
    await waitFor(() => expect(mocks.getSummary).toHaveBeenCalledTimes(2))
    expect(toastMock.success).toHaveBeenCalledWith('套餐升级成功')
  })

  it('点击刷新按钮重新加载摘要与流水并展示旋转动效', async () => {
    renderPanel()

    await waitFor(() => expect(mocks.getSummary).toHaveBeenCalledTimes(1))
    const refreshButton = screen.getByRole('button', { name: '刷新' })
    await waitFor(() => expect(refreshButton).not.toBeDisabled())
    fireEvent.click(refreshButton)

    await waitFor(() => expect(refreshButton).toBeDisabled())
    expect(refreshButton).toHaveAttribute('aria-busy', 'true')
    expect(refreshButton.querySelector('svg')).toHaveClass('animate-spin')

    await waitFor(() => expect(mocks.getSummary).toHaveBeenCalledTimes(2))
    expect(mocks.getLedger).toHaveBeenCalledTimes(2)
    await waitFor(() => expect(refreshButton).not.toBeDisabled())
    expect(refreshButton).toHaveAttribute('aria-busy', 'false')
  })

  it('充值积分：提交数量后调用接口并刷新数据', async () => {
    renderPanel()

    fireEvent.click(await screen.findByRole('button', { name: '充值积分' }))
    fireEvent.change(screen.getByLabelText('充值数量'), { target: { value: '50' } })
    fireEvent.click(screen.getByRole('button', { name: '确认充值' }))

    await waitFor(() => expect(mocks.recharge).toHaveBeenCalledWith(50))
    await waitFor(() => expect(mocks.getSummary).toHaveBeenCalledTimes(2))
    expect(toastMock.success).toHaveBeenCalledWith('积分充值成功')
  })

  it('渲染套餐状态、剩余额度、有效期与流水入口', async () => {
    renderPanel()
    expect((await screen.findAllByText('生效中')).length).toBeGreaterThan(0)
    expect(screen.getAllByText('1800').length).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: '升级套餐' })).toBeTruthy()
    expect(screen.getByRole('button', { name: '充值积分' })).toBeTruthy()
    expect(await screen.findByText('套餐额度')).toBeTruthy()
  })

  it('无可用额度时显示阻断原因', async () => {
    mocks.getSummary.mockResolvedValue({
      sources: [],
      total_granted: 0,
      total_consumed: 0,
      total_remaining: 0,
      can_chat: false,
      block_reason: 'no_credit',
      subscription_status: 'none',
      effective_until: null,
    })
    renderPanel()
    expect(await screen.findByText('暂无可用额度，请升级套餐或充值积分')).toBeTruthy()
    expect(screen.getAllByText('暂无可用额度').length).toBeGreaterThan(0)
  })

  it('豁免角色展示套餐豁免且不显示阻断提示', async () => {
    mocks.getSummary.mockResolvedValue({
      sources: [],
      total_granted: 0,
      total_consumed: 0,
      total_remaining: 0,
      can_chat: true,
      block_reason: null,
      subscription_status: 'none',
      effective_until: null,
      plan_exempt: true,
    })
    renderPanel()
    expect(await screen.findByText('套餐豁免')).toBeTruthy()
    expect(screen.getByText('超级管理员与平台管理员不受套餐计划与积分额度限制。')).toBeTruthy()
    expect(screen.queryByText('暂无可用额度，请升级套餐或充值积分')).toBeNull()
  })
})
