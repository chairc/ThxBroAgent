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
import { UserPlanPanel } from './user-plan-panel'

const mocks = vi.hoisted(() => ({
  listPlans: vi.fn(),
  updatePlan: vi.fn(),
  assignUserSubscription: vi.fn(),
  assignOrganizationSubscription: vi.fn(),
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

describe('UserPlanPanel', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((fn) => fn.mockReset())
    mocks.listPlans.mockResolvedValue({
      plans: [{
        key: 'pro',
        name: 'Pro',
        rank: 10,
        description: '',
        is_default: false,
        is_public: true,
        status: 'active',
        entitlements: { 'storage.bytes': 10, 'models.tier': 'standard' },
      }],
    })
    mocks.updatePlan.mockResolvedValue({})
  })

  it('数字权益按数值回写，字符串权益保持字符串', async () => {
    renderPanel()

    const storageInput = await screen.findByLabelText('storage.bytes')
    fireEvent.change(storageInput, { target: { value: '20' } })
    fireEvent.click(screen.getByRole('button', { name: '保存' }))

    await waitFor(() => expect(mocks.updatePlan).toHaveBeenCalled())
    const [planKey, payload] = mocks.updatePlan.mock.calls[0]
    expect(planKey).toBe('pro')
    expect(payload.entitlements).toEqual({
      'storage.bytes': 20,
      'models.tier': 'standard',
    })
  })
})
