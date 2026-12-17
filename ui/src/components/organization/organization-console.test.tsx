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

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { OrganizationConsole } from './organization-console'

const mocks = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  put: vi.fn(),
  del: vi.fn(),
  replace: vi.fn(),
  search: '',
  enabled: true,
  motionEnabled: false,
}))

vi.mock('@/lib/api/fetch', () => ({
  get: mocks.get,
  post: mocks.post,
  put: mocks.put,
  del: mocks.del,
}))

vi.mock('next/navigation', () => ({
  usePathname: () => '/organization',
  useRouter: () => ({ replace: mocks.replace, push: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(mocks.search),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: () => true }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => ({ organization_console: mocks.enabled }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: mocks.motionEnabled }),
}))

const ORGANIZATION = {
  org_id: 'org-1',
  slug: 'acme',
  name: 'Acme',
  description: '',
  owner_user_id: 'u1',
  status: 'active',
  member_count: 1,
  plan_key: null,
}

const ORG_PERMISSION = {
  code: 'org.read',
  resource: 'org',
  action: 'read',
  category: 'organization',
  surface: 'organization',
  name: 'View organization',
  description: '',
  is_builtin: true,
}

const PLATFORM_PERMISSION = {
  ...ORG_PERMISSION,
  code: 'admin.users.write',
  category: 'admin',
  surface: 'admin',
}

/** 构造按路径返回的 fetch.get 替身 */
function stubGet() {
  mocks.get.mockImplementation(async (path: string) => {
    if (path === '/organization/organizations') return [ORGANIZATION]
    if (path.endsWith('/members')) {
      return {
        org_id: 'org-1',
        members: [{
          user_id: 'u2',
          username: 'alice',
          platform_role: 'user',
          member_status: 'active',
          role_ids: ['role-member'],
          roles: [{ role_id: 'role-member', key: 'member', name: 'Member' }],
        }],
      }
    }
    if (path.endsWith('/roles')) {
      return {
        roles: [{
          role_id: 'role-member',
          org_id: 'org-1',
          key: 'member',
          name: 'Member',
          description: '',
          is_system: true,
          scope: 'organization',
          permission_codes: ['org.read'],
          assignment_count: 1,
        }],
      }
    }
    if (path.endsWith('/permissions')) {
      return {
        permissions: [ORG_PERMISSION, PLATFORM_PERMISSION],
        categories: {},
      }
    }
    if (path.includes('/authz-audit')) {
      return {
        events: [{
          id: 'evt-1',
          scope: 'organization',
          org_id: 'org-1',
          actor_user_id: 'u1',
          actor_role: 'user',
          action: 'role.update',
          target_type: 'role',
          target_id: 'role-member',
          target_user_id: null,
          detail: {},
          occurred_at: '2026-12-14T10:00:00',
        }],
        pagination: { page: 1, page_size: 50, total: 1, total_pages: 1 },
      }
    }
    throw new Error(`unexpected path: ${path}`)
  })
}

/** 渲染组织控制台 */
function renderConsole() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <OrganizationConsole />
    </I18nProvider>,
  )
}

/** 记录 animate 调用 */
function stubAnimate() {
  const animate = vi.fn((...args: unknown[]) => {
    void args
    return { cancel: vi.fn() } as unknown as Animation
  })
  Object.defineProperty(Element.prototype, 'animate', {
    value: animate,
    configurable: true,
    writable: true,
  })
  return animate
}

describe('OrganizationConsole', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((value) => {
      if (typeof value === 'function' && 'mockReset' in value) value.mockReset()
    })
    mocks.search = ''
    mocks.enabled = true
    mocks.motionEnabled = false
    stubGet()
  })

  afterEach(() => {
    Reflect.deleteProperty(Element.prototype, 'animate')
  })

  it('只请求 /organization/**，不触达 /admin/**', async () => {
    renderConsole()

    expect((await screen.findAllByText('Acme')).length).toBeGreaterThan(0)

    const paths = mocks.get.mock.calls.map((call) => String(call[0]))
    expect(paths.length).toBeGreaterThan(0)
    expect(paths.every((path) => path.startsWith('/organization/'))).toBe(true)
    expect(paths.some((path) => path.includes('/admin'))).toBe(false)
  })

  it('成员分区使用独立接口', async () => {
    mocks.search = 'view=members'
    renderConsole()

    expect(await screen.findByText('alice')).toBeInTheDocument()
    expect(mocks.get).toHaveBeenCalledWith('/organization/organizations/org-1/members')
  })

  it('权限分区不展示平台管理码', async () => {
    mocks.search = 'view=permissions'
    renderConsole()

    expect(await screen.findByText('org.read')).toBeInTheDocument()
    expect(screen.queryByText('admin.users.write')).toBeNull()
  })

  it('审计分区读取组织审计接口', async () => {
    mocks.search = 'view=audit'
    renderConsole()

    expect(await screen.findByText('role.update')).toBeInTheDocument()
    expect(mocks.get.mock.calls.some(
      (call) => String(call[0]).includes('/organization/organizations/org-1/authz-audit'),
    )).toBe(true)
  })

  it('开关关闭时展示禁用说明且不发请求', async () => {
    mocks.enabled = false
    renderConsole()

    expect(await screen.findByText('组织控制台未启用')).toBeInTheDocument()
    expect(mocks.get).not.toHaveBeenCalled()
  })

  it('动效开启时切换 ?view= 播放内容入场', async () => {
    mocks.motionEnabled = true
    const animate = stubAnimate()
    mocks.search = ''
    const renderTree = () => (
      <I18nProvider initialLocale="zh-CN">
        <OrganizationConsole />
      </I18nProvider>
    )
    const { rerender } = render(renderTree())

    expect((await screen.findAllByText('Acme')).length).toBeGreaterThan(0)

    mocks.search = 'view=members'
    rerender(renderTree())

    expect(animate).toHaveBeenCalledTimes(1)
    expect(animate.mock.calls[0][0]).toEqual([
      { opacity: 0, transform: 'translateY(6px) scale(0.995)' },
      { opacity: 1, transform: 'translateY(0) scale(1)' },
    ])
  })

  it('动效关闭时切换 ?view= 无动画', async () => {
    const animate = stubAnimate()
    mocks.search = ''
    const renderTree = () => (
      <I18nProvider initialLocale="zh-CN">
        <OrganizationConsole />
      </I18nProvider>
    )
    const { rerender } = render(renderTree())

    expect((await screen.findAllByText('Acme')).length).toBeGreaterThan(0)

    mocks.search = 'view=members'
    rerender(renderTree())

    expect(animate).not.toHaveBeenCalled()
  })
})
