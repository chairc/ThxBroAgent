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
import { fireEvent, render, screen, within } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { SidebarProvider } from '@/components/ui/sidebar'
import type { UiFeatures } from '@/lib/api/features'
import { AdminNavTree } from './admin-nav-tree'

const mocks = vi.hoisted(() => ({
  replace: vi.fn(),
  push: vi.fn(),
  /** 模拟地址栏 ?tab= 取值(空串表示无参数) */
  search: '',
  role: 'super_admin' as 'super_admin' | 'admin' | 'user',
  library: false,
}))

const ADMIN_PAGE_PERMISSIONS = [
  'page.admin.users',
  'page.admin.skills',
  'page.admin.bots',
  'page.admin.model',
  'page.admin.services',
  'page.admin.toolpacks',
  'page.admin.content',
  'page.admin.reviews',
  'page.admin.releases',
  'page.admin.config',
]

vi.mock('next/navigation', () => ({
  usePathname: () => '/admin',
  useRouter: () => ({ replace: mocks.replace, push: mocks.push, refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(mocks.search),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    user: { role: mocks.role },
    isAdmin: mocks.role !== 'user',
    isSuperAdmin: mocks.role === 'super_admin',
    isOrgManager: false,
    permissions: mocks.role === 'admin' ? ADMIN_PAGE_PERMISSIONS : [],
    can: (code: string) => mocks.role === 'super_admin' || ADMIN_PAGE_PERMISSIONS.includes(code),
  }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => ({ library: mocks.library }) as unknown as UiFeatures,
}))

/** jsdom 默认没有 matchMedia, SidebarProvider 的移动端判定需要它 */
function stubMatchMedia() {
  vi.stubGlobal(
    'matchMedia',
    vi.fn((query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }))
  )
}

/** 渲染管理台导航树 */
function renderTree() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <SidebarProvider>
        <AdminNavTree />
      </SidebarProvider>
    </I18nProvider>
  )
}

describe('AdminNavTree', () => {
  beforeEach(() => {
    mocks.replace.mockReset()
    mocks.push.mockReset()
    mocks.search = ''
    mocks.role = 'super_admin'
    mocks.library = false
    stubMatchMedia()
  })

  it('超管按顺序渲染七个大类', () => {
    renderTree()

    const nav = screen.getByRole('navigation', { name: '系统管理导航' })
    const labels = within(nav)
      .getAllByRole('button')
      .map((button) => button.textContent?.trim())
    expect(labels).toEqual([
      '用户管理',
      '技能管理',
      'Bot 管理',
      '能力接入',
      '内容管理',
      '资产与配额',
      '平台设置',
    ])
  })

  it('普通管理员不展示资产与配额大类', () => {
    mocks.role = 'admin'
    renderTree()

    expect(screen.queryByText('资产与配额')).toBeNull()
    expect(screen.getByText('用户管理')).toBeInTheDocument()
    expect(screen.getByText('平台设置')).toBeInTheDocument()
  })

  it('资料库关闭时隐藏资料库配额', () => {
    renderTree()
    fireEvent.click(screen.getByRole('button', { name: '展开资产与配额' }))

    expect(screen.getByText('资产总览')).toBeInTheDocument()
    expect(screen.getByText('孤儿资产')).toBeInTheDocument()
    expect(screen.queryByText('资料库配额')).toBeNull()
  })

  it('资料库开启时展示资料库配额', () => {
    mocks.library = true
    renderTree()
    fireEvent.click(screen.getByRole('button', { name: '展开资产与配额' }))

    expect(screen.getByText('资料库配额')).toBeInTheDocument()
  })

  it('单成员大类父项即叶子, 点击直接切换视图', () => {
    mocks.search = 'tab=skills'
    renderTree()

    fireEvent.click(screen.getByRole('button', { name: '用户管理' }))

    expect(mocks.replace).toHaveBeenCalledWith('/admin?tab=users', { scroll: false })
  })

  it('多成员大类父项只展开, 不触发导航', () => {
    renderTree()
    const parent = screen.getByRole('button', { name: '展开能力接入' })

    fireEvent.click(parent)

    expect(mocks.replace).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: '收起能力接入' })).toHaveAttribute(
      'aria-expanded',
      'true'
    )
    expect(screen.getByText('模型供应商')).toBeInTheDocument()
    expect(screen.getByText('服务管理')).toBeInTheDocument()
    expect(screen.getByText('工具包')).toBeInTheDocument()
  })

  it('?tab=services 时高亮服务管理并自动展开能力接入', () => {
    mocks.search = 'tab=services'
    renderTree()

    expect(screen.getByRole('button', { name: '服务管理' })).toHaveAttribute(
      'aria-current',
      'page'
    )
    expect(screen.getByRole('button', { name: '收起能力接入' })).toHaveAttribute(
      'aria-expanded',
      'true'
    )
  })

  it('旧别名 thirdparty 解析为通用配置并高亮平台设置', () => {
    mocks.search = 'tab=thirdparty'
    renderTree()

    expect(screen.getByRole('button', { name: '通用配置' })).toHaveAttribute(
      'aria-current',
      'page'
    )
    expect(screen.getByRole('button', { name: '收起平台设置' })).toBeInTheDocument()
  })

  it('点击子项写入 ?tab= 且不新增历史记录', () => {
    mocks.search = 'tab=services'
    renderTree()

    fireEvent.click(screen.getByRole('button', { name: '工具包' }))

    expect(mocks.replace).toHaveBeenCalledWith('/admin?tab=toolpacks', { scroll: false })
  })
})
