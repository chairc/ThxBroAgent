'use client'

import React from 'react'
import { usePathname, useRouter } from 'next/navigation'
import { SidebarProvider } from '@/components/ui/sidebar'
import { SessionsProvider } from '@/providers/sessions-provider'
import { ProjectsProvider } from '@/providers/projects-provider'
import { AuthProvider, useAuth } from '@/providers/auth-provider'
import { ThemeProvider } from '@/providers/theme-provider'
import { MotionProvider } from '@/providers/motion-provider'
import { AppSettingsProvider } from '@/providers/app-settings-provider'
import { I18nProvider } from '@/i18n/provider'
import type { SupportedLocale } from '@/i18n/config'
import { Toaster } from '@/components/ui/sonner'
import { LeftPanel } from '@/components/sessions/left-panel'
import { Skeleton } from '@/components/ui/skeleton'

export function AuthGuard({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading, isAdmin, isOrgManager } = useAuth()
  const pathname = usePathname()
  const router = useRouter()

  // SSO集成: 公开路径为登录页和SSO回调页
  const isLoginPath = pathname === '/login'
  const isCallbackPath = pathname === '/callback'
  const isPublicPath = isLoginPath || isCallbackPath
  // 平台管理台（/admin）仅平台管理员；组织管理员/所有者使用独立 /organization
  const isAdminPath = pathname.startsWith('/admin')
  const isOrganizationPath = pathname.startsWith('/organization')
  const canEnterAdmin = isAdmin
  const canEnterOrganization = isOrgManager && !isAdmin

  React.useEffect(() => {
    if (isLoading) return
    if (!isAuthenticated && !isPublicPath) {
      router.push('/login')
    } else if (isAuthenticated && isLoginPath) {
      router.push('/')
    } else if (isAuthenticated && isAdminPath && !canEnterAdmin) {
      // 组织管理员访问平台管理台时改走独立组织控制台；普通用户回首页
      router.push(isOrgManager ? '/organization' : '/')
    } else if (isAuthenticated && isOrganizationPath && !canEnterOrganization) {
      // 平台管理员使用 /admin；普通用户无组织控制台入口
      router.push(isAdmin ? '/admin' : '/')
    }
  }, [
    isAuthenticated, isLoading, isPublicPath, isLoginPath, isAdminPath,
    isOrganizationPath, canEnterAdmin, canEnterOrganization, isOrgManager,
    isAdmin, router,
  ])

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

  if (isAuthenticated && isAdminPath && !canEnterAdmin) {
    return null
  }

  if (isAuthenticated && isOrganizationPath && !canEnterOrganization) {
    return null
  }

  return <>{children}</>
}

function LayoutContent({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  // SSO集成: 登录页和回调页不显示侧边栏
  const isAuthPage = pathname === '/login' || pathname === '/callback'
  // 组织控制台是独立管理页: 不渲染会话侧栏，保持与平台管理台一致的全屏管理布局
  const isOrganizationConsole = pathname.startsWith('/organization')

  if (isAuthPage) {
    return <>{children}</>
  }

  if (isOrganizationConsole) {
    return <div className="h-full overflow-hidden bg-background">{children}</div>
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
            {children}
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
      </MotionProvider>
    </ThemeProvider>
  )
}
