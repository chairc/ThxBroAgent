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
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { SidebarProvider } from '@/components/ui/sidebar'
import { LeftPanel } from './left-panel'

const mocks = vi.hoisted(() => ({
  pathname: '/admin',
  push: vi.fn(),
  replace: vi.fn(),
  /** 动效总开关: 默认关闭, 与未挂载 Provider 时的兜底一致 */
  motionEnabled: false,
  /** 授权码集合; null 表示放行全部 */
  allowedCodes: null as string[] | null,
  /** 任务总览开关 */
  taskLedger: false,
  /** 发现引导开关(分组入口形态) */
  discoveryGuide: false,
  /** 快捷键绑定（默认无绑定，测试按需注入） */
  bindings: {} as Record<string, string>,
  /** 运行中一键新建开关 */
  parallelDispatch: false,
  /** 新建会话接口与本地插入 */
  createSession: vi.fn(),
  prependSession: vi.fn(),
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
    can: (code: string) => !mocks.allowedCodes || mocks.allowedCodes.includes(code),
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
  useSessions: () => ({ sessions: [], prependSession: mocks.prependSession }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => ({
    library: false,
    discovery_guide: mocks.discoveryGuide,
    task_ledger: mocks.taskLedger,
    parallel_dispatch: mocks.parallelDispatch,
  }),
}))

vi.mock('@/hooks/use-shortcut-bindings', () => ({
  useShortcutBindings: () => mocks.bindings,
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
  sessionApi: { createSession: mocks.createSession },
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
    mocks.allowedCodes = null
    mocks.taskLedger = false
    mocks.discoveryGuide = false
    mocks.bindings = {}
    mocks.parallelDispatch = false
    mocks.createSession.mockReset()
    mocks.prependSession.mockReset()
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

  it('无 asset 读码时隐藏前台入口与任务列表', () => {
    mocks.pathname = '/'
    mocks.allowedCodes = []
    renderPanel()

    expect(screen.queryByText('新建任务')).toBeNull()
    expect(screen.queryByText('自动化任务')).toBeNull()
    expect(screen.queryByText('Bot 群聊')).toBeNull()
    expect(screen.queryByText('我的服务')).toBeNull()
    expect(screen.queryByText('session-list-mock')).toBeNull()
  })

  it('仅任务读码时只读展示任务列表并隐藏新建任务入口', () => {
    mocks.pathname = '/'
    mocks.allowedCodes = ['asset.task.read']
    renderPanel()

    expect(screen.queryByText('新建任务')).toBeNull()
    expect(screen.getByText('session-list-mock')).toBeInTheDocument()
  })

  it('按各域读码展示任务总览/自动化/Bot/服务入口', () => {
    mocks.pathname = '/'
    mocks.taskLedger = true
    mocks.discoveryGuide = true
    mocks.allowedCodes = [
      'asset.task.read',
      'asset.task.overview.read',
      'asset.automation.read',
      'asset.bot.read',
      'asset.mcp.read',
    ]
    renderPanel()

    expect(screen.getByText('任务总览')).toBeInTheDocument()
    expect(screen.getByText('自动化任务')).toBeInTheDocument()
    expect(screen.getByText('Bot 群聊')).toBeInTheDocument()
    expect(screen.getByText('我的服务')).toBeInTheDocument()
    expect(screen.queryByText('新建任务')).toBeNull()
    expect(screen.queryByText('技能')).toBeNull()
  })

  it('无对应 asset 权限时导航快捷键不跳转', () => {
    mocks.pathname = '/'
    mocks.allowedCodes = ['asset.task.read']
    mocks.bindings = { n: 'alt+n', a: 'alt+a' }
    renderPanel()

    fireEvent.keyDown(window, { code: 'KeyN', altKey: true })
    fireEvent.keyDown(window, { code: 'KeyA', altKey: true })

    expect(mocks.push).not.toHaveBeenCalled()
  })

  it('具备权限时导航快捷键跳转对应页面', () => {
    mocks.pathname = '/'
    mocks.allowedCodes = ['asset.task.read', 'asset.task.write', 'asset.automation.read']
    mocks.bindings = { n: 'alt+n', a: 'alt+a' }
    renderPanel()

    fireEvent.keyDown(window, { code: 'KeyN', altKey: true })
    fireEvent.keyDown(window, { code: 'KeyA', altKey: true })

    expect(mocks.push).toHaveBeenNthCalledWith(1, '/')
    expect(mocks.push).toHaveBeenNthCalledWith(2, '/automation')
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

  it('运行中一键新建会话创建空会话并跳转到新会话', async () => {
    mocks.pathname = '/'
    mocks.allowedCodes = ['asset.task.read', 'asset.task.write']
    mocks.parallelDispatch = true
    mocks.createSession.mockResolvedValue({ session_id: 's-new' })
    renderPanel()

    fireEvent.click(screen.getByTestId('new-session-quick'))

    await waitFor(() => expect(mocks.push).toHaveBeenCalledWith('/sessions/s-new'))
    expect(mocks.prependSession).toHaveBeenCalledWith({ session_id: 's-new' })
  })
})
