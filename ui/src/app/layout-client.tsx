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

'use client'

import React from 'react'
import { usePathname, useRouter } from 'next/navigation'
import { SidebarProvider } from '@/components/ui/sidebar'
import { SessionsProvider } from '@/providers/sessions-provider'
import { ProjectsProvider } from '@/providers/projects-provider'
import { AuthProvider, useAuth } from '@/providers/auth-provider'
import { ThemeProvider } from '@/providers/theme-provider'
import { ThemeStyleProvider } from '@/providers/theme-style-provider'
import { MotionProvider } from '@/providers/motion-provider'
import { AppSettingsProvider } from '@/providers/app-settings-provider'
import { I18nProvider } from '@/i18n/provider'
import type { SupportedLocale } from '@/i18n/config'
import { Toaster } from '@/components/ui/sonner'
import { LeftPanel } from '@/components/sessions/left-panel'
import { FrontendRouteGuard } from '@/components/frontend-route-guard'
import { Skeleton } from '@/components/ui/skeleton'

interface AuthRedirectState {
  isLoading: boolean
  isAuthenticated: boolean
  isPublicPath: boolean
  isLoginPath: boolean
  isAdminPath: boolean
  isOrgConsolePath: boolean
  isAdmin: boolean
  isOrgManager: boolean
}

/**
 * 计算未认证/越权访问时的重定向目标
 *
 * Args:
 *   state: 认证状态与当前路径特征
 *
 * Returns:
 *   需要跳转的目标路径；无需跳转时返回 null
 */
function resolveAuthRedirect(state: AuthRedirectState): string | null {
  const {
    isLoading,
    isAuthenticated,
    isPublicPath,
    isLoginPath,
    isAdminPath,
    isOrgConsolePath,
    isAdmin,
    isOrgManager,
  } = state

  if (isLoading) return null
  if (!isAuthenticated && !isPublicPath) return '/login'
  if (isAuthenticated && isLoginPath) return '/'
  if (isAuthenticated && isAdminPath && !isAdmin) {
    // 组织管理员访问 /admin 时重定向到组织管理页(保留查询参数), 普通用户回首页
    const search = typeof window === 'undefined' ? '' : window.location.search
    return isOrgManager ? `/organization${search}` : '/'
  }
  if (isAuthenticated && isOrgConsolePath && !isOrgManager) {
    // 组织控制台面向组织管理员; 平台管理员回 /admin(组织管理在那里只读查看)
    return isAdmin ? '/admin' : '/'
  }
  return null
}

export function AuthGuard({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading, isAdmin, isOrgManager } = useAuth()
  const pathname = usePathname()
  const router = useRouter()

  // SSO集成: 公开路径为登录页和SSO回调页
  const isLoginPath = pathname === '/login'
  const isCallbackPath = pathname === '/callback'
  const isPublicPath = isLoginPath || isCallbackPath
  // /admin 仅平台管理员; 组织 owner/admin 使用独立的 /organization 路由
  const isAdminPath = pathname.startsWith('/admin')
  const isOrgConsolePath = pathname.startsWith('/organization')
  const canEnterAdmin = isAdmin || isOrgManager

  React.useEffect(() => {
    const target = resolveAuthRedirect({
      isLoading,
      isAuthenticated,
      isPublicPath,
      isLoginPath,
      isAdminPath,
      isOrgConsolePath,
      isAdmin,
      isOrgManager,
    })
    if (target) router.push(target)
  }, [isAuthenticated, isLoading, isPublicPath, isLoginPath, isAdminPath, isOrgConsolePath, isAdmin, isOrgManager, canEnterAdmin, router])

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="space-y-4">
          <Skeleton className="h-8 w-64" />
          <Skeleton className="h-4 w-48" />
        </div>
      </div>
    )
  }

  if (!isAuthenticated && !isPublicPath) {
    return null
  }

  if (isAuthenticated && isLoginPath) {
    return null
  }

  if (isAuthenticated && isAdminPath && !isAdmin) {
    return null
  }

  if (isAuthenticated && isOrgConsolePath && !isOrgManager) {
    return null
  }

  return <>{children}</>
}

function LayoutContent({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  // SSO集成: 登录页和回调页不显示侧边栏
  const isAuthPage = pathname === '/login' || pathname === '/callback'

  if (isAuthPage) {
    return <>{children}</>
  }

  return (
    <SessionsProvider>
      <ProjectsProvider>
        <SidebarProvider
          className="h-full overflow-hidden"
          style={{
            '--sidebar-width': '300px',
            '--sidebar-width-icon': '300px',
          } as React.CSSProperties}
        >
          <LeftPanel />
          <div className="flex-1 bg-background h-full overflow-hidden">
            <FrontendRouteGuard>{children}</FrontendRouteGuard>
          </div>
        </SidebarProvider>
      </ProjectsProvider>
    </SessionsProvider>
  )
}

export function RootLayoutClient({
  children,
  initialLocale,
  i18nEnabled = false,
}: Readonly<{
  children: React.ReactNode;
  /** 服务端解析出的首屏语言 */
  initialLocale?: SupportedLocale;
  /** 后端是否开启 i18n */
  i18nEnabled?: boolean;
}>) {
  return (
    <ThemeProvider>
      <MotionProvider>
        <ThemeStyleProvider>
          <I18nProvider initialLocale={initialLocale} i18nEnabled={i18nEnabled}>
            <AppSettingsProvider>
              <AuthProvider>
                <AuthGuard>
                  <LayoutContent>{children}</LayoutContent>
                </AuthGuard>
              </AuthProvider>
            </AppSettingsProvider>
            <Toaster position="top-center" richColors />
          </I18nProvider>
        </ThemeStyleProvider>
      </MotionProvider>
    </ThemeProvider>
  )
}
