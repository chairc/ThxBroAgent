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
import { render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { FrontendRouteGuard } from './frontend-route-guard'

const mocks = vi.hoisted(() => ({
  pathname: '/',
  can: vi.fn<(code: string) => boolean>(() => true),
}))

vi.mock('next/navigation', () => ({
  usePathname: () => mocks.pathname,
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: mocks.can }),
}))

/** 渲染路由门控 */
function renderGuard() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <FrontendRouteGuard>
        <div>route-content</div>
      </FrontendRouteGuard>
    </I18nProvider>,
  )
}

describe('FrontendRouteGuard', () => {
  beforeEach(() => {
    mocks.pathname = '/'
    mocks.can.mockReset()
  })

  it('缺少对应读码时不挂载页面并提示无权限', () => {
    mocks.pathname = '/automation'
    mocks.can.mockReturnValue(false)
    renderGuard()

    expect(screen.getByText('暂无访问该页面的权限。')).toBeInTheDocument()
    expect(screen.queryByText('route-content')).toBeNull()
  })

  it('具备对应读码时渲染页面', () => {
    mocks.pathname = '/automation'
    mocks.can.mockImplementation((code: string) => code === 'asset.automation.read')
    renderGuard()

    expect(screen.getByText('route-content')).toBeInTheDocument()
  })

  it('/library 满足知识库或文件库任一读码即可访问', () => {
    mocks.pathname = '/library'
    mocks.can.mockImplementation((code: string) => code === 'asset.library.drive.read')
    renderGuard()

    expect(screen.getByText('route-content')).toBeInTheDocument()
  })

  it('管理台路径不在前台规则内，交由 AuthGuard', () => {
    mocks.pathname = '/admin/users'
    mocks.can.mockReturnValue(false)
    renderGuard()

    expect(screen.getByText('route-content')).toBeInTheDocument()
  })
})
