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
import { fireEvent, render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { SidebarProvider } from '@/components/ui/sidebar'
import { LeftPanel } from './left-panel'

const mocks = vi.hoisted(() => ({
  pathname: '/admin',
  push: vi.fn(),
  replace: vi.fn(),
  /** 动效总开关: 默认关闭, 与未挂载 Provider 时的兜底一致 */
  motionEnabled: false,
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: mocks.motionEnabled }),
}))

vi.mock('next/navigation', () => ({
  usePathname: () => mocks.pathname,
  useRouter: () => ({ push: mocks.push, replace: mocks.replace, refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    user: { username: 'admin', phone: '', avatar: '', role: 'super_admin' },
    logout: vi.fn(),
    isAdmin: true,
    isAuthenticated: true,
  }),
}))

vi.mock('@/providers/app-settings-provider', () => ({
  useAppSettings: () => ({
    app_name: 'ThxBro',
    app_header_mode: 'icon',
    app_banner: '',
    app_banner_dark: '',
    app_logo_dark: '',
    nav: { knowledge: false, skills: false, plugins: false, more: false },
  }),
  useAppLogoUrl: () => '/logo.png',
}))

vi.mock('@/providers/projects-provider', () => ({
  useProjects: () => ({ projects: [], activeProjectId: null, setActiveProjectId: vi.fn() }),
}))

vi.mock('@/hooks/use-sessions', () => ({
  useSessions: () => ({ sessions: [], prependSession: vi.fn() }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => ({
    library: false,
    discovery_guide: false,
    task_ledger: false,
    parallel_dispatch: false,
  }),
}))

vi.mock('@/hooks/use-shortcut-bindings', () => ({
  useShortcutBindings: () => ({}),
}))

vi.mock('@/components/sessions/session-list', () => ({
  SessionList: () => <div>session-list-mock</div>,
}))

vi.mock('@/components/projects/project-list', () => ({
  ProjectList: () => <div>project-list-mock</div>,
}))

vi.mock('@/components/admin/admin-nav-tree', () => ({
  AdminNavTree: () => <div>admin-nav-tree-mock</div>,
}))

vi.mock('@/components/settings/settings-dialog', () => ({
  SettingsDialog: () => null,
}))

vi.mock('@/components/toggles/theme-toggle', () => ({
  ThemeToggle: () => null,
  ThemeModeMenuItems: () => null,
}))

vi.mock('@/components/toggles/locale-toggle', () => ({
  LocaleMenuItems: () => null,
}))

vi.mock('@/components/toggles/motion-toggle', () => ({
  MotionToggle: () => null,
}))

vi.mock('@/lib/api', () => ({
  sessionApi: { createSession: vi.fn() },
}))

vi.mock('sonner', () => ({
  toast: { error: vi.fn() },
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

/** 渲染左侧面板的固定结构, 供 rerender 复用 */
function panelTree() {
  return (
    <I18nProvider initialLocale="zh-CN">
      <SidebarProvider>
        <LeftPanel />
      </SidebarProvider>
    </I18nProvider>
  )
}

/** 渲染左侧面板 */
function renderPanel() {
  return render(panelTree())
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

describe('LeftPanel 管理态', () => {
  beforeEach(() => {
    mocks.pathname = '/admin'
    mocks.push.mockReset()
    mocks.replace.mockReset()
    mocks.motionEnabled = false
    stubMatchMedia()
  })

  afterEach(() => {
    Reflect.deleteProperty(Element.prototype, 'animate')
  })

  it('/admin 下切换为管理台树形导航', () => {
    renderPanel()

    expect(screen.getByText('系统管理')).toBeInTheDocument()
    expect(screen.getByText('admin-nav-tree-mock')).toBeInTheDocument()
    expect(screen.queryByText('新建任务')).toBeNull()
    expect(screen.queryByText('session-list-mock')).toBeNull()
    expect(screen.queryByText('project-list-mock')).toBeNull()
  })

  it('左下角点击返回前台回到首页', () => {
    renderPanel()

    fireEvent.click(screen.getByRole('button', { name: '返回前台' }))

    expect(mocks.push).toHaveBeenCalledWith('/')
  })

  it('前台路由保持原有功能条与任务区', () => {
    mocks.pathname = '/'
    renderPanel()

    expect(screen.getByText('新建任务')).toBeInTheDocument()
    expect(screen.getByText('session-list-mock')).toBeInTheDocument()
    expect(screen.queryByText('admin-nav-tree-mock')).toBeNull()
    expect(screen.queryByText('返回前台')).toBeNull()
  })

  it('动效开启时前台进入管理台播放一次侧栏过渡', () => {
    mocks.motionEnabled = true
    const animate = stubAnimate()
    mocks.pathname = '/'
    const { rerender } = renderPanel()

    expect(animate).not.toHaveBeenCalled()

    mocks.pathname = '/admin'
    rerender(panelTree())

    expect(animate).toHaveBeenCalledTimes(1)
    expect(animate.mock.calls[0][0]).toEqual([
      { opacity: 0, transform: 'translateX(-8px)' },
      { opacity: 1, transform: 'translateX(0)' },
    ])
  })

  it('动效关闭时进入管理台瞬时切换', () => {
    const animate = stubAnimate()
    mocks.pathname = '/'
    const { rerender } = renderPanel()

    mocks.pathname = '/admin'
    rerender(panelTree())

    expect(screen.getByText('admin-nav-tree-mock')).toBeInTheDocument()
    expect(animate).not.toHaveBeenCalled()
  })
})
