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

import { useState } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { Network, Plug } from 'lucide-react'
import { I18nProvider } from '@/i18n/provider'
import { AdminSectionLayout, type AdminSectionTab } from './admin-section-layout'

const mocks = vi.hoisted(() => ({ motionEnabled: true }))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: mocks.motionEnabled }),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

type TabKey = 'mcp' | 'a2a'

const TABS: AdminSectionTab<TabKey>[] = [
  { value: 'mcp', label: 'MCP', icon: Plug },
  { value: 'a2a', label: 'A2A', icon: Network },
]

/** 受控外壳: 点击标签真实切换 value, 用于观察切换时的过渡 */
function Harness() {
  const [value, setValue] = useState<TabKey>('mcp')
  return (
    <I18nProvider initialLocale="zh-CN">
      <AdminSectionLayout ariaLabel="测试标签" tabs={TABS} value={value} onChange={setValue}>
        <div data-testid="panel">{value}</div>
      </AdminSectionLayout>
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
  mocks.motionEnabled = true
})

afterEach(() => {
  Reflect.deleteProperty(Element.prototype, 'animate')
})

describe('AdminSectionLayout 标签切换', () => {
  it('首次挂载不播放过渡', () => {
    const animate = stubAnimate()

    render(<Harness />)

    expect(animate).not.toHaveBeenCalled()
  })

  it('动效开启时点击侧边标签播放一次内容入场', () => {
    const animate = stubAnimate()
    render(<Harness />)

    fireEvent.click(screen.getByRole('button', { name: 'A2A' }))

    expect(screen.getByTestId('panel')).toHaveTextContent('a2a')
    expect(animate).toHaveBeenCalledTimes(1)
    const [frames, timing] = animate.mock.calls[0]
    expect(frames).toEqual([
      { opacity: 0, transform: 'translateY(6px) scale(0.995)' },
      { opacity: 1, transform: 'translateY(0) scale(1)' },
    ])
    expect(timing).toEqual({ duration: 200, easing: 'ease-out' })
  })

  it('动效关闭时瞬时切换且不播放任何动画', () => {
    mocks.motionEnabled = false
    const animate = stubAnimate()
    render(<Harness />)

    fireEvent.click(screen.getByRole('button', { name: 'A2A' }))

    expect(screen.getByTestId('panel')).toHaveTextContent('a2a')
    expect(animate).not.toHaveBeenCalled()
  })

  it('标签切换时右侧内容整块重挂载', () => {
    mocks.motionEnabled = false
    render(<Harness />)
    const before = screen.getByTestId('panel')

    fireEvent.click(screen.getByRole('button', { name: 'A2A' }))

    const after = screen.getByTestId('panel')
    expect(after).not.toBe(before)
    expect(after).toHaveTextContent('a2a')
  })
})
