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
  // 系统管理路径需要平台管理员或至少一个组织的 owner/admin
  const isAdminPath = pathname.startsWith('/admin')
  const canEnterAdmin = isAdmin || isOrgManager

  React.useEffect(() => {
    if (isLoading) return
    if (!isAuthenticated && !isPublicPath) {
      router.push('/login')
    } else if (isAuthenticated && isLoginPath) {
      router.push('/')
    } else if (isAuthenticated && isAdminPath && !canEnterAdmin) {
      // 普通用户访问系统管理页,重定向到首页
      router.push('/')
    }
  }, [isAuthenticated, isLoading, isPublicPath, isLoginPath, isAdminPath, canEnterAdmin, router])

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
