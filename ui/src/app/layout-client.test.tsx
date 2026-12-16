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

import { describe, expect, it, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'

const push = vi.fn()
let pathname = '/'
let authState = {
  isAuthenticated: false,
  isLoading: false,
  isAdmin: false,
  isOrgManager: false,
}

vi.mock('next/navigation', () => ({
  usePathname: () => pathname,
  useRouter: () => ({ push }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => authState,
}))

vi.mock('@/components/ui/sidebar', () => ({
  SidebarProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}))

vi.mock('@/components/sessions/left-panel', () => ({
  LeftPanel: () => null,
}))

vi.mock('@/providers/sessions-provider', () => ({
  SessionsProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}))

vi.mock('@/providers/projects-provider', () => ({
  ProjectsProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}))

vi.mock('@/providers/theme-provider', () => ({
  ThemeProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}))

vi.mock('@/providers/motion-provider', () => ({
  MotionProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}))

vi.mock('@/providers/app-settings-provider', () => ({
  AppSettingsProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}))

vi.mock('@/i18n/provider', () => ({
  I18nProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}))

vi.mock('@/components/ui/sonner', () => ({
  Toaster: () => null,
}))

import { AuthGuard } from './layout-client'

const CONTENT = 'callback-content'

function renderGuard() {
  return render(
    <AuthGuard>
      <p>{CONTENT}</p>
    </AuthGuard>,
  )
}

describe('AuthGuard', () => {
  beforeEach(() => {
    push.mockReset()
    pathname = '/'
    authState = {
      isAuthenticated: false,
      isLoading: false,
      isAdmin: false,
      isOrgManager: false,
    }
  })

  it('已登录访问 /callback 时不跳转并渲染回调页', async () => {
    pathname = '/callback'
    authState = { isAuthenticated: true, isLoading: false, isAdmin: false }

    renderGuard()

    await waitFor(() => expect(screen.getByText(CONTENT)).toBeInTheDocument())
    expect(push).not.toHaveBeenCalled()
  })

  it('已登录访问 /login 时跳转首页', async () => {
    pathname = '/login'
    authState = { isAuthenticated: true, isLoading: false, isAdmin: false }

    renderGuard()

    await waitFor(() => expect(push).toHaveBeenCalledWith('/'))
    expect(screen.queryByText(CONTENT)).toBeNull()
  })

  it('未登录访问 /callback 时停留在回调页', async () => {
    pathname = '/callback'

    renderGuard()

    await waitFor(() => expect(screen.getByText(CONTENT)).toBeInTheDocument())
    expect(push).not.toHaveBeenCalled()
  })

  it('未登录访问受保护路由时跳转登录页', async () => {
    pathname = '/'

    renderGuard()

    await waitFor(() => expect(push).toHaveBeenCalledWith('/login'))
    expect(screen.queryByText(CONTENT)).toBeNull()
  })

  it('组织管理员访问 /admin 时重定向到 /organization', async () => {
    pathname = '/admin'
    authState = {
      isAuthenticated: true, isLoading: false, isAdmin: false, isOrgManager: true,
    }
    window.history.replaceState(null, '', '/admin?tab=users&view=roles')

    renderGuard()

    await waitFor(() => expect(push).toHaveBeenCalledWith('/organization?tab=users&view=roles'))
    expect(screen.queryByText(CONTENT)).toBeNull()
    window.history.replaceState(null, '', '/')
  })

  it('组织管理员访问 /organization 时正常渲染', async () => {
    pathname = '/organization'
    authState = {
      isAuthenticated: true, isLoading: false, isAdmin: false, isOrgManager: true,
    }

    renderGuard()

    await waitFor(() => expect(screen.getByText(CONTENT)).toBeInTheDocument())
    expect(push).not.toHaveBeenCalled()
  })

  it('普通用户访问 /organization 时跳转首页', async () => {
    pathname = '/organization'
    authState = {
      isAuthenticated: true, isLoading: false, isAdmin: false, isOrgManager: false,
    }

    renderGuard()

    await waitFor(() => expect(push).toHaveBeenCalledWith('/'))
    expect(screen.queryByText(CONTENT)).toBeNull()
  })

  it('平台管理员访问 /admin 时正常渲染', async () => {
    pathname = '/admin?tab=users'
    authState = {
      isAuthenticated: true, isLoading: false, isAdmin: true, isOrgManager: false,
    }

    renderGuard()

    await waitFor(() => expect(screen.getByText(CONTENT)).toBeInTheDocument())
    expect(push).not.toHaveBeenCalled()
  })
})
