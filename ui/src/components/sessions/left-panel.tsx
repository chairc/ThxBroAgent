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

import { usePathname, useRouter } from 'next/navigation'
import { Suspense, useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  ChevronUp,
  CircleHelp,
  Github,
  LogIn,
  LogOut,
  Settings,
  Settings2,
  SunMoon,
  User,
} from 'lucide-react'
import { Sidebar, SidebarContent, SidebarFooter } from '@/components/ui/sidebar'
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { Separator } from '@/components/ui/separator'
import { Skeleton } from '@/components/ui/skeleton'
import { REPOSITORY_URL } from '@/lib/config/app-config'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ENTRY_BAR_CLASS, ForegroundPanelContent } from '@/components/sessions/foreground-panel-content'
import { LeftPanelHeader } from '@/components/sessions/left-panel-header'
import { ThemeModeMenuItems } from '@/components/toggles/theme-toggle'
import { LocaleMenuItems } from '@/components/toggles/locale-toggle'
import { MotionToggle } from '@/components/toggles/motion-toggle'
import { AdminNavTree } from '@/components/admin/admin-nav-tree'
import { SettingsDialog } from '@/components/settings/settings-dialog'
import type { SettingsSectionId } from '@/components/settings/settings-nav'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { playPanelEnter } from '@/lib/ui/motion-transition'
import { useAuth } from '@/providers/auth-provider'

/**
 * 左侧面板
 *
 * 竖向四段式布局:
 *  1. 基础功能: 新建任务 / 自动化任务 / 知识库 / 技能 / 插件 / 更多
 *  2. 项目: 新建项目, 并把对话(会话)移入项目
 *  3. 任务: 当前用户的全部对话(选中项目时按项目过滤)
 *  4. 个人信息: 点击左下角弹出菜单(设置/系统管理/登录/退出登录)
 *
 * 进入管理台(`/admin` 或组织管理 `/organization`)时切换为管理台样式:
 * 三段内容替换为系统管理树形导航, 左下角提供「返回前台」按钮并保留用户菜单;
 * 离开后恢复原前台结构。平台管理员走 /admin, 组织 owner/admin 走 /organization。
 * 前台三段内容由 `ForegroundPanelContent` 承载, 顶部品牌与主题切换由 `LeftPanelHeader` 承载。
 */
export function LeftPanel() {
  const router = useRouter()
  const pathname = usePathname()
  const { t } = useI18n()
  const { user, logout, isAdmin, isOrgManager, isAuthenticated } = useAuth()
  // 管理入口: 平台管理员进 /admin; 组织 owner/admin 进独立的 /organization (URL 与平台管理区分)
  const canEnterAdmin = isAdmin || isOrgManager
  const isOrgOnlyManager = isOrgManager && !isAdmin
  const adminHome = isOrgOnlyManager ? '/organization' : '/admin'
  // 管理台样式: 平台管理员在 /admin, 组织管理员在 /organization, 与路由守卫保持同一判定
  const isAdminConsole = canEnterAdmin && (
    pathname.startsWith('/admin')
    || (isOrgOnlyManager && pathname.startsWith('/organization'))
  )
  const isSuperAdmin = user?.role === 'super_admin'
  // 任务区收起状态(点击「任务」标题切换); 留在面板层, 管理台/前台切换不重置
  const [tasksCollapsed, setTasksCollapsed] = useState(false)
  // 「更多」下拉菜单受控状态(悬停自动展开/Alt+M 可切换); 留在面板层, 管理台/前台切换不重置
  const [moreOpen, setMoreOpen] = useState(false)
  // 设置窗口开关(左下角齿轮行触发)
  const [settingsOpen, setSettingsOpen] = useState(false)
  // 设置窗口默认面板(第三方关联回调后自动打开个人主页)
  const [settingsSection, setSettingsSection] = useState<SettingsSectionId>('general')
  // 管理台 / 前台切换时对侧栏内容播放一次过渡, 不重建会话与项目数据
  const sidebarContentRef = useRef<HTMLDivElement>(null)
  const { enabled: motionEnabled } = useMotion()
  const previousAdminConsoleRef = useRef(isAdminConsole)

  // 第三方关联完成后回到 /?settings=profile: 自动打开设置并定位到个人主页;
  // 无可用模型时聊天选择器/设置面板也会带 ?settings=customModel 直达自定义模型
  useEffect(() => {
    if (typeof window === 'undefined') return
    const target = new URLSearchParams(window.location.search).get('settings')
    const section: SettingsSectionId | null =
      target === 'profile' || target === 'customModel' ? target : null
    if (!section) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 挂载时按回调页携带的 query 打开设置
    setSettingsSection(section)
    setSettingsOpen(true)
    window.history.replaceState(null, '', window.location.pathname)
  }, [])

  // 聊天选择器「未配置模型」: 局部事件打开设置-自定义模型(不跳路由, 保留当前会话)
  useEffect(() => {
    const handler = (event: Event) => {
      const section = (event as CustomEvent<{ section?: string }>).detail?.section
      if (section !== 'customModel' && section !== 'plan') return
      setSettingsSection(section)
      setSettingsOpen(true)
    }
    window.addEventListener('app:open-settings', handler)
    return () => window.removeEventListener('app:open-settings', handler)
  }, [])

  // 前台 / 管理台切换: 对侧栏内容播放一次横向淡入, 避免面板内容瞬间跳变
  useEffect(() => {
    if (previousAdminConsoleRef.current === isAdminConsole) return
    previousAdminConsoleRef.current = isAdminConsole
    if (!motionEnabled) return
    playPanelEnter(sidebarContentRef.current, isAdminConsole ? 'left' : 'right')
  }, [isAdminConsole, motionEnabled])

  return (
    <Sidebar>
      {/* 面板自身不再放展开/收起按钮: 统一由各页面左上角的按钮控制 */}
      {/* 高度与会话页 header 对齐: 60px(标题 28 + 副标题 16 + py-2 16) */}
      <LeftPanelHeader isAdminConsole={isAdminConsole} adminHome={adminHome} />

      <SidebarContent className="p-2 gap-3 overflow-hidden">
        <div ref={sidebarContentRef} className="flex min-h-0 flex-1 flex-col gap-3">
          {isAdminConsole ? (
            <div className="flex min-h-0 flex-1 flex-col gap-2">
              <div className="flex items-center justify-between gap-2 px-2 pt-1">
                <span className="text-xs font-medium tracking-wide text-muted-foreground">
                  {t('admin.system.panel.title')}
                </span>
                {isSuperAdmin && (
                  <span className="rounded bg-primary/10 px-1.5 py-0.5 text-xs font-medium text-primary">
                    {t('admin.system.role.superAdmin')}
                  </span>
                )}
              </div>
              <div className="min-h-0 flex-1 overflow-y-auto">
                {/* Suspense: AdminNavTree 读取 ?tab=, 避免预渲染 CSR bailout */}
                <Suspense
                  fallback={
                    <div className="flex flex-col gap-1 px-1">
                      <Skeleton className="h-7 w-full" />
                      <Skeleton className="h-7 w-full" />
                      <Skeleton className="h-7 w-full" />
                    </div>
                  }
                >
                  <AdminNavTree />
                </Suspense>
              </div>
            </div>
          ) : (
            <ForegroundPanelContent
              tasksCollapsed={tasksCollapsed}
              setTasksCollapsed={setTasksCollapsed}
              moreOpen={moreOpen}
              setMoreOpen={setMoreOpen}
            />
          )}
        </div>
      </SidebarContent>

      {/* 第四部分: 个人信息(点击左下角弹出菜单) */}
      <SidebarFooter className="p-2">
        {/* 管理台返回入口: 回到前台首页, 保留用户菜单 */}
        {isAdminConsole && (
          <button
            type="button"
            title={t('admin.system.panel.backToFront')}
            aria-label={t('admin.system.panel.backToFront')}
            onClick={() => router.push('/')}
            className={ENTRY_BAR_CLASS}
          >
            <span className="flex items-center gap-2 min-w-0">
              <ArrowLeft className="h-4 w-4 shrink-0 text-muted-foreground" />
              <span className="truncate">{t('admin.system.panel.backToFront')}</span>
            </span>
          </button>
        )}
        <Separator className="mb-2" />
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className="flex w-full items-center justify-between gap-2 rounded-md p-1.5 transition-colors hover:bg-sidebar-accent outline-none cursor-pointer"
            >
              <div className="flex items-center gap-2 min-w-0">
                <Avatar className="h-8 w-8">
                  {user?.avatar ? (
                    <AvatarImage
                      src={user.avatar}
                      alt={user.username || t('nav.user.fallbackName')}
                    />
                  ) : null}
                  <AvatarFallback>
                    <User className="h-4 w-4" />
                  </AvatarFallback>
                </Avatar>
                <div className="flex flex-col min-w-0 text-left">
                  <span className="text-sm font-medium truncate">
                    {isAuthenticated ? user?.username || t('nav.user.fallbackName') : t('nav.user.signedOut')}
                  </span>
                  <span className="text-xs text-muted-foreground truncate">
                    {isAuthenticated ? user?.phone || '' : t('nav.user.signInHint')}
                  </span>
                </div>
              </div>
              <ChevronUp className="h-4 w-4 shrink-0 text-muted-foreground" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            side="top"
            align="start"
            className="w-(--radix-dropdown-menu-trigger-width) min-w-56"
          >
            {/* 设置入口: 打开双栏设置窗口, 置于系统管理之上 */}
            <DropdownMenuItem
              className="cursor-pointer"
              data-testid="settings-entry"
              onClick={() => setSettingsOpen(true)}
            >
              <Settings />
              {t('settings.entry')}
            </DropdownMenuItem>
            {/* 管理台内不再重复展示系统设置入口 */}
            {canEnterAdmin && !isAdminConsole && (
              <DropdownMenuItem className="cursor-pointer" onClick={() => router.push(adminHome)}>
                <Settings2 />
                {t('nav.menu.systemSettings')}
              </DropdownMenuItem>
            )}
            {/* 外观设置: 与系统设置/登录退出同级的菜单项, 鼠标移入右侧弹出主题与语言子菜单 */}
            <DropdownMenuSub>
              <DropdownMenuSubTrigger className="cursor-pointer">
                <SunMoon />
                {t('nav.menu.appearance')}
              </DropdownMenuSubTrigger>
              <DropdownMenuSubContent>
                <ThemeModeMenuItems />
                <DropdownMenuSeparator />
                <LocaleMenuItems />
                <DropdownMenuSeparator />
                <MotionToggle className="cursor-default" />
              </DropdownMenuSubContent>
            </DropdownMenuSub>
            <DropdownMenuSeparator />
            {/* 帮助与更多: 鼠标移入右侧弹出子菜单(项目 GitHub 地址) */}
            <DropdownMenuSub>
              <DropdownMenuSubTrigger className="cursor-pointer">
                <CircleHelp />
                {t('nav.menu.help')}
              </DropdownMenuSubTrigger>
              <DropdownMenuSubContent>
                <DropdownMenuItem asChild className="cursor-pointer">
                  <a
                    href={REPOSITORY_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <Github />
                    {t('nav.menu.repository')}
                  </a>
                </DropdownMenuItem>
              </DropdownMenuSubContent>
            </DropdownMenuSub>
            <DropdownMenuSeparator />
            {isAuthenticated ? (
              <DropdownMenuItem
                variant="destructive"
                className="cursor-pointer"
                onClick={() => void logout()}
              >
                <LogOut />
                {t('nav.menu.signOut')}
              </DropdownMenuItem>
            ) : (
              <DropdownMenuItem className="cursor-pointer" onClick={() => router.push('/login')}>
                <LogIn />
                {t('nav.menu.signIn')}
              </DropdownMenuItem>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
        <SettingsDialog open={settingsOpen} onOpenChange={setSettingsOpen} initialSection={settingsSection} />
      </SidebarFooter>
    </Sidebar>
  )
}
