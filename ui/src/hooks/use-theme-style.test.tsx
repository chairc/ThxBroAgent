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

import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, renderHook } from '@testing-library/react'
import { MotionProvider } from '@/providers/motion-provider'
import { ThemeStyleProvider, useThemeStyle } from '@/providers/theme-style-provider'
import { THEME_ATTR, THEME_STORAGE_KEY } from '@/lib/ui/theme-registry'
import { useThemeStyleTransition } from './use-theme-style'

/** 模拟 View Transitions API（jsdom 无原生实现），回调立即执行 */
function stubViewTransition() {
  const startViewTransition = vi.fn((callback: () => void) => {
    callback()
    return { ready: Promise.resolve(), finished: Promise.resolve() }
  })
  Object.defineProperty(document, 'startViewTransition', {
    configurable: true,
    value: startViewTransition,
  })
  return startViewTransition
}

/** 系统未开启「减少动态效果」：动效默认生效 */
function stubMatchMedia() {
  const mediaQueryList = {
    matches: false,
    media: '(prefers-reduced-motion: reduce)',
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  }
  vi.stubGlobal('matchMedia', vi.fn(() => mediaQueryList))
}

function wrapper({ children }: { children: ReactNode }) {
  return (
    <MotionProvider>
      <ThemeStyleProvider>{children}</ThemeStyleProvider>
    </MotionProvider>
  )
}

describe('useThemeStyleTransition', () => {
  beforeEach(() => {
    window.localStorage.clear()
    document.documentElement.removeAttribute(THEME_ATTR)
    document.documentElement.className = ''
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    delete (document as { startViewTransition?: unknown }).startViewTransition
    delete (document.documentElement as { animate?: unknown }).animate
  })

  it('Provider 外调用不抛错，仍同步写入属性', () => {
    const { result } = renderHook(() => useThemeStyleTransition())

    act(() => {
      result.current('azure')
    })

    expect(document.documentElement.getAttribute(THEME_ATTR)).toBe('azure')
  })

  it('切换后写入属性、持久化并广播当前风格', () => {
    const { result } = renderHook(
      () => ({ transition: useThemeStyleTransition(), style: useThemeStyle() }),
      { wrapper },
    )

    act(() => {
      result.current.transition('ink')
    })

    expect(document.documentElement.getAttribute(THEME_ATTR)).toBe('ink')
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('ink')
    expect(result.current.style.themeId).toBe('ink')
  })

  it('动效开启时在 View Transitions 回调内同步写入属性', () => {
    stubMatchMedia()
    const startViewTransition = stubViewTransition()
    document.documentElement.animate = vi.fn() as unknown as typeof document.documentElement.animate
    const { result } = renderHook(() => useThemeStyleTransition(), { wrapper })

    act(() => {
      result.current('aurora')
    })

    expect(startViewTransition).toHaveBeenCalledTimes(1)
    expect(document.documentElement.getAttribute(THEME_ATTR)).toBe('aurora')
  })

  it('切换风格不触碰明暗模式的 .dark 类', () => {
    document.documentElement.classList.add('dark')
    const { result } = renderHook(() => useThemeStyleTransition(), { wrapper })

    act(() => {
      result.current('azure')
    })

    expect(document.documentElement.classList.contains('dark')).toBe(true)
  })
})
