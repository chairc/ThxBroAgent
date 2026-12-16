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
import { render } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { SystemManagementPanel } from './system-management-panel'

const mocks = vi.hoisted(() => ({
  /** 模拟地址栏 ?tab= 取值 */
  search: 'tab=users',
  /** 动效总开关 */
  motionEnabled: true,
  /** 挂载时的共享数据请求: 永不 resolve, 避免异步 setState 干扰断言 */
  listMCPServers: vi.fn(() => new Promise(() => {})),
  listA2AServers: vi.fn(() => new Promise(() => {})),
}))

vi.mock('next/navigation', () => ({
  useSearchParams: () => new URLSearchParams(mocks.search),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    user: { role: 'super_admin' },
    isAdmin: true,
    isSuperAdmin: true,
    isOrgManager: false,
    permissions: [],
    can: () => true,
  }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => ({ library: false }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: mocks.motionEnabled }),
}))

vi.mock('@/lib/api', () => ({
  adminApi: {
    listMCPServers: mocks.listMCPServers,
    listA2AServers: mocks.listA2AServers,
  },
}))

vi.mock('@/components/ui/page-header', () => ({ PageHeader: () => null }))
vi.mock('./user-center', () => ({ UserCenter: () => null }))
vi.mock('./service-management', () => ({ ServiceManagement: () => null }))
vi.mock('./general-config', () => ({ GeneralConfig: () => null }))
vi.mock('./model-provider', () => ({ ModelProvider: () => null }))
vi.mock('./content-governance', () => ({ ContentGovernance: () => null }))
vi.mock('./skill-management', () => ({ SkillManagement: () => null }))
vi.mock('./desktop-release-manager', () => ({ DesktopReleaseManager: () => null }))
vi.mock('./tool-pack-management', () => ({ ToolPackManagement: () => null }))
vi.mock('./bot-management', () => ({ BotManagement: () => null }))
vi.mock('./asset-overview', () => ({ AssetOverview: () => null }))
vi.mock('./content-review', () => ({ ContentReview: () => null }))
vi.mock('./drive-quota-admin', () => ({ DriveQuotaAdmin: () => null }))
vi.mock('./orphan-assets', () => ({ OrphanAssets: () => null }))

/** 渲染系统管理面板 */
function panelTree() {
  return (
    <I18nProvider initialLocale="zh-CN">
      <SystemManagementPanel />
    </I18nProvider>
  )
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

beforeEach(() => {
  mocks.search = 'tab=users'
  mocks.motionEnabled = true
})

afterEach(() => {
  Reflect.deleteProperty(Element.prototype, 'animate')
})

describe('SystemManagementPanel 视图切换', () => {
  it('动效开启时切换 ?tab= 播放内容区入场', () => {
    const animate = stubAnimate()
    const { rerender } = render(panelTree())

    // 首次进入内容区播放一次入场
    expect(animate).toHaveBeenCalledTimes(1)

    mocks.search = 'tab=services'
    rerender(panelTree())

    expect(animate).toHaveBeenCalledTimes(2)
    expect(animate.mock.calls[1][0]).toEqual([
      { opacity: 0, transform: 'translateY(6px) scale(0.995)' },
      { opacity: 1, transform: 'translateY(0) scale(1)' },
    ])
  })

  it('动效关闭时切换 ?tab= 瞬时完成且无动画', () => {
    mocks.motionEnabled = false
    const animate = stubAnimate()
    const { rerender } = render(panelTree())

    mocks.search = 'tab=services'
    rerender(panelTree())

    expect(animate).not.toHaveBeenCalled()
  })
})
