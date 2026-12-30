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

import Link from 'next/link'
import { SidebarHeader } from '@/components/ui/sidebar'
import { useSidebar } from '@/components/ui/sidebar'
import { isPanelHovered } from '@/components/sessions/foreground-panel-content'
import { ThemeToggle } from '@/components/toggles/theme-toggle'
import { useAppLogoUrl, useAppSettings } from '@/providers/app-settings-provider'

/** 品牌图标 + 名称属性 */
type BrandIconTextProps = {
  appName: string
  logoUrl: string
  logoDarkUrl: string
}

/**
 * 品牌图标 + 平台名称
 *
 * 深色 LOGO 通过 Tailwind dark: 变体渲染, 跟随 .dark 类自动切换外观,
 * 避免 JS 读取主题导致水合前后闪烁; 未配置深色 LOGO 时沿用浅色版本。
 */
function BrandIconText({ appName, logoUrl, logoDarkUrl }: BrandIconTextProps) {
  return (
    <>
      {logoDarkUrl ? (
        <>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={logoUrl}
            alt={appName}
            width={24}
            height={24}
            className="h-6 w-6 shrink-0 rounded object-cover dark:hidden"
          />
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={logoDarkUrl}
            alt={appName}
            width={24}
            height={24}
            className="hidden h-6 w-6 shrink-0 rounded object-cover dark:block"
          />
        </>
      ) : (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={logoUrl}
          alt={appName}
          width={24}
          height={24}
          className="h-6 w-6 shrink-0 rounded object-cover"
        />
      )}
      <span className="truncate text-sm font-semibold">{appName}</span>
    </>
  )
}

/** 面板顶部栏属性 */
type LeftPanelHeaderProps = {
  /** 管理台形态(决定品牌入口的目标路由) */
  isAdminConsole: boolean
  /** 管理台首页地址(平台管理员 /admin, 组织管理员 /organization) */
  adminHome: string
}

/**
 * 面板顶部栏
 *
 * 渲染品牌入口(后台可切换「Banner 图片」或「图标 + 名称」)与主题切换按钮;
 * 菜单展开期间锁定收起态悬停浮层, 避免鼠标移入菜单时面板收起。
 */
export function LeftPanelHeader({ isAdminConsole, adminHome }: LeftPanelHeaderProps) {
  const {
    app_name: appName,
    app_header_mode: headerMode,
    app_banner: bannerUrl,
    app_banner_dark: bannerDarkUrl,
    app_logo_dark: logoDarkUrl,
  } = useAppSettings()
  const logoUrl = useAppLogoUrl()
  const { open: sidebarOpen, isMobile, openPeek, closePeekSoon, setPeekHold } = useSidebar()
  const homeHref = isAdminConsole ? adminHome : '/'
  // 配置深色 Banner 时浅色 Banner 图片隐藏, 否则单独展示
  const bannerLightImageClass = bannerDarkUrl ? 'dark:hidden' : ''

  return (
    <SidebarHeader className="flex-row items-center justify-between h-[60px] shrink-0 px-2">
      {/* Logo 位: 后台可切换「Banner 图片」或「图标 + 名称」, 点击回到新建任务页 */}
      {headerMode === 'banner' && (bannerUrl || bannerDarkUrl) ? (
        <Link
          href={homeHref}
          title={appName}
          className="flex min-w-0 flex-1 items-center rounded-md px-1 py-0.5 outline-none transition-opacity hover:opacity-80"
        >
          {/* Banner 单图: 按原始宽高比自适应(限高保持与标题栏对齐, 限宽避免挤压主题切换) */}
          {bannerUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={bannerUrl}
              alt={appName}
              className={`h-auto max-h-10 w-auto max-w-full object-contain ${bannerLightImageClass}`}
            />
          ) : (
            // 仅配置深色 Banner 时, 浅色外观回退图标 + 文字
            <span className="flex min-w-0 items-center gap-2 dark:hidden">
              <BrandIconText appName={appName} logoUrl={logoUrl} logoDarkUrl={logoDarkUrl} />
            </span>
          )}
          {bannerDarkUrl && (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={bannerDarkUrl}
              alt={appName}
              className="hidden h-auto max-h-10 w-auto max-w-full object-contain dark:block"
            />
          )}
        </Link>
      ) : (
        <Link
          href={homeHref}
          title={appName}
          className="flex min-w-0 items-center gap-2 rounded-md px-1 py-0.5 outline-none transition-opacity hover:opacity-80"
        >
          <BrandIconText appName={appName} logoUrl={logoUrl} logoDarkUrl={logoDarkUrl} />
        </Link>
      )}
      {/* 主题切换(点击展开): 菜单展开期间锁定浮层, 避免鼠标移入菜单时面板收起 */}
      <ThemeToggle
        onOpenChange={(open) => {
          if (sidebarOpen || isMobile) return
          if (open) {
            openPeek()
            setPeekHold(true)
          } else {
            setPeekHold(false)
            // 鼠标已移回面板内则保持浮层, 由面板自身的 mouseleave 负责收起
            if (!isPanelHovered()) closePeekSoon()
          }
        }}
      />
    </SidebarHeader>
  )
}
