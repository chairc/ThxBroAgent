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
import { UserDetailDialog } from './user-detail-dialog'

const api = vi.hoisted(() => ({
  listOrganizations: vi.fn(),
  listRoles: vi.fn(),
  getEffectiveAccess: vi.fn(),
  setUserRoles: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
  usePathname: () => '/admin',
  useSearchParams: () => new URLSearchParams(),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    isSuperAdmin: false,
    can: () => true,
  }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: false }),
}))

vi.mock('@/lib/api', () => ({ adminApi: api }))

const target: AdminUser = {
  user_id: 'a1',
  username: 'ops',
  phone: '',
  role: 'admin',
  is_active: true,
}

function renderDialog() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <UserDetailDialog user={target} onClose={vi.fn()} />
    </I18nProvider>,
  )
}

describe('UserDetailDialog 套餐豁免', () => {
  beforeAll(() => {
    Element.prototype.scrollTo = () => {}
  })

  beforeEach(() => {
    Object.values(api).forEach((fn) => fn.mockReset())
    api.listOrganizations.mockResolvedValue({ organizations: [] })
    api.listRoles.mockResolvedValue({ roles: [] })
    api.getEffectiveAccess.mockResolvedValue({
      user_id: 'a1',
      username: 'ops',
      platform_role: 'admin',
      roles: [],
      permissions: [],
      entitlements: {
        plan_key: null,
        plan_name: null,
        source: 'none',
        values: {},
        exempt: true,
      },
    })
  })

  it('有效权益展示套餐豁免标记', async () => {
    renderDialog()

    await waitFor(() => expect(api.getEffectiveAccess).toHaveBeenCalled())
    expect(await screen.findByText('套餐豁免')).toBeTruthy()
  })

  it('旧响应缺少 exempt 字段时按平台身份兜底判定', async () => {
    api.getEffectiveAccess.mockResolvedValue({
      user_id: 'a1',
      username: 'ops',
      platform_role: 'admin',
      roles: [],
      permissions: [],
      entitlements: { plan_key: null, plan_name: null, source: 'none', values: {} },
    })
    renderDialog()

    await waitFor(() => expect(api.getEffectiveAccess).toHaveBeenCalled())
    expect(await screen.findByText('套餐豁免')).toBeTruthy()
  })
})
