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
import { fireEvent, render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { LeftPanelHeader } from './left-panel-header'

const mocks = vi.hoisted(() => ({
  headerMode: 'icon' as 'icon' | 'banner',
  banner: '',
  bannerDark: '',
  logoDark: '',
  sidebarOpen: false,
  isMobile: false,
  panelHovered: false,
  openPeek: vi.fn(),
  closePeekSoon: vi.fn(),
  setPeekHold: vi.fn(),
}))

vi.mock('next/link', () => ({
  default: ({
    href,
    title,
    className,
    children,
  }: {
    href: string
    title?: string
    className?: string
    children: ReactNode
  }) => (
    <a href={href} title={title} className={className}>
      {children}
    </a>
  ),
}))

vi.mock('@/components/ui/sidebar', () => ({
  SidebarHeader: ({ className, children }: { className?: string; children: ReactNode }) => (
    <div data-testid="sidebar-header" className={className}>
      {children}
    </div>
  ),
  useSidebar: () => ({
    open: mocks.sidebarOpen,
    isMobile: mocks.isMobile,
    openPeek: mocks.openPeek,
    closePeekSoon: mocks.closePeekSoon,
    setPeekHold: mocks.setPeekHold,
  }),
}))

vi.mock('@/providers/app-settings-provider', () => ({
  useAppSettings: () => ({
    app_name: 'ThxBro',
    app_header_mode: mocks.headerMode,
    app_banner: mocks.banner,
    app_banner_dark: mocks.bannerDark,
    app_logo_dark: mocks.logoDark,
  }),
  useAppLogoUrl: () => '/logo.png',
}))

vi.mock('@/components/sessions/foreground-panel-content', () => ({
  isPanelHovered: () => mocks.panelHovered,
}))

vi.mock('@/components/toggles/theme-toggle', () => ({
  ThemeToggle: ({ onOpenChange }: { onOpenChange?: (open: boolean) => void }) => (
    <>
      <button type="button" onClick={() => onOpenChange?.(true)}>
        theme-open
      </button>
      <button type="button" onClick={() => onOpenChange?.(false)}>
        theme-close
      </button>
    </>
  ),
}))

describe('LeftPanelHeader', () => {
  beforeEach(() => {
    mocks.headerMode = 'icon'
    mocks.banner = ''
    mocks.bannerDark = ''
    mocks.logoDark = ''
    mocks.sidebarOpen = false
    mocks.isMobile = false
    mocks.panelHovered = false
    mocks.openPeek.mockReset()
    mocks.closePeekSoon.mockReset()
    mocks.setPeekHold.mockReset()
  })

  it('图标模式渲染平台名称与单张浅色 LOGO，并链接到前台首页', () => {
    render(<LeftPanelHeader isAdminConsole={false} adminHome="/admin" />)

    expect(screen.getByTitle('ThxBro').getAttribute('href')).toBe('/')
    expect(screen.getByText('ThxBro')).toBeInTheDocument()
    const images = screen.getAllByRole('img')
    expect(images).toHaveLength(1)
    expect(images[0].getAttribute('src')).toBe('/logo.png')
  })

  it('配置深色 LOGO 时同时渲染浅色与深色两张图标', () => {
    mocks.logoDark = '/logo-dark.png'
    render(<LeftPanelHeader isAdminConsole={false} adminHome="/admin" />)

    const images = screen.getAllByRole('img')
    expect(images).toHaveLength(2)
    expect(images[0].getAttribute('src')).toBe('/logo.png')
    expect(images[0].className).toContain('dark:hidden')
    expect(images[1].getAttribute('src')).toBe('/logo-dark.png')
    expect(images[1].className).toContain('dark:block')
  })

  it('管理台形态下品牌入口指向管理台首页', () => {
    render(<LeftPanelHeader isAdminConsole adminHome="/organization" />)

    expect(screen.getByTitle('ThxBro').getAttribute('href')).toBe('/organization')
  })

  it('Banner 模式展示同一张横幅，且仅配置深色横幅时浅色回退品牌图标', () => {
    mocks.headerMode = 'banner'
    mocks.banner = '/banner.png'
    const { rerender } = render(<LeftPanelHeader isAdminConsole={false} adminHome="/admin" />)

    const images = screen.getAllByRole('img')
    expect(images).toHaveLength(1)
    expect(images[0].getAttribute('src')).toBe('/banner.png')
    expect(screen.queryByText('ThxBro')).toBeNull()

    mocks.banner = ''
    mocks.bannerDark = '/banner-dark.png'
    rerender(<LeftPanelHeader isAdminConsole={false} adminHome="/admin" />)

    expect(screen.getByText('ThxBro')).toBeInTheDocument()
    expect(screen.getAllByRole('img')).toHaveLength(2)
  })

  it('主题菜单展开时锁定浮层，关闭时按指针位置释放', () => {
    const { rerender } = render(<LeftPanelHeader isAdminConsole={false} adminHome="/admin" />)

    fireEvent.click(screen.getByText('theme-open'))
    expect(mocks.openPeek).toHaveBeenCalledTimes(1)
    expect(mocks.setPeekHold).toHaveBeenCalledWith(true)

    fireEvent.click(screen.getByText('theme-close'))
    expect(mocks.setPeekHold).toHaveBeenCalledWith(false)
    expect(mocks.closePeekSoon).toHaveBeenCalledTimes(1)

    mocks.panelHovered = true
    fireEvent.click(screen.getByText('theme-close'))
    expect(mocks.closePeekSoon).toHaveBeenCalledTimes(1)

    mocks.sidebarOpen = true
    rerender(<LeftPanelHeader isAdminConsole={false} adminHome="/admin" />)
    fireEvent.click(screen.getByText('theme-open'))
    expect(mocks.openPeek).toHaveBeenCalledTimes(1)
  })
})
