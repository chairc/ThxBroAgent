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

import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { MotionProvider, useMotion } from './motion-provider'
import { MOTION_STORAGE_KEY } from '@/lib/ui/motion'

/** 构造可切换的 matchMedia 假实现（jsdom 默认不提供） */
function mockMatchMedia(matches: boolean) {
  const listeners = new Set<(event: MediaQueryListEvent) => void>()
  const mediaQueryList = {
    matches,
    media: '(prefers-reduced-motion: reduce)',
    onchange: null,
    addEventListener: (_: string, listener: (event: MediaQueryListEvent) => void) => {
      listeners.add(listener)
    },
    removeEventListener: (_: string, listener: (event: MediaQueryListEvent) => void) => {
      listeners.delete(listener)
    },
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  }
  vi.stubGlobal('matchMedia', vi.fn(() => mediaQueryList))
  return mediaQueryList
}

function Consumer() {
  const { preference, enabled, setPreference } = useMotion()
  return (
    <div>
      <span data-testid="preference">{preference}</span>
      <span data-testid="enabled">{String(enabled)}</span>
      <button type="button" onClick={() => setPreference('on')}>开启</button>
      <button type="button" onClick={() => setPreference('off')}>关闭</button>
    </div>
  )
}

describe('MotionProvider', () => {
  beforeEach(() => {
    window.localStorage.clear()
    vi.unstubAllGlobals()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('Provider 外使用 useMotion 不抛错且默认关闭', () => {
    render(<Consumer />)
    expect(screen.getByTestId('preference').textContent).toBe('system')
    expect(screen.getByTestId('enabled').textContent).toBe('false')
  })

  it('默认跟随系统：未开启减少动态效果时生效', () => {
    mockMatchMedia(false)
    render(
      <MotionProvider>
        <Consumer />
      </MotionProvider>,
    )
    expect(screen.getByTestId('preference').textContent).toBe('system')
    expect(screen.getByTestId('enabled').textContent).toBe('true')
    expect(document.documentElement.getAttribute('data-motion')).toBe('on')
  })

  it('系统开启减少动态效果时默认关闭', () => {
    mockMatchMedia(true)
    render(
      <MotionProvider>
        <Consumer />
      </MotionProvider>,
    )
    expect(screen.getByTestId('enabled').textContent).toBe('false')
    expect(document.documentElement.getAttribute('data-motion')).toBe('off')
  })

  it('切换偏好后持久化并更新 HTML 属性', () => {
    mockMatchMedia(false)
    render(
      <MotionProvider>
        <Consumer />
      </MotionProvider>,
    )

    act(() => {
      fireEvent.click(screen.getByText('关闭'))
    })
    expect(window.localStorage.getItem(MOTION_STORAGE_KEY)).toBe('off')
    expect(screen.getByTestId('enabled').textContent).toBe('false')
    expect(document.documentElement.getAttribute('data-motion')).toBe('off')

    act(() => {
      fireEvent.click(screen.getByText('开启'))
    })
    expect(window.localStorage.getItem(MOTION_STORAGE_KEY)).toBe('on')
    expect(screen.getByTestId('enabled').textContent).toBe('true')
    expect(document.documentElement.getAttribute('data-motion')).toBe('on')
  })

  it('读取已保存的关闭偏好', () => {
    mockMatchMedia(false)
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'off')
    render(
      <MotionProvider>
        <Consumer />
      </MotionProvider>,
    )
    expect(screen.getByTestId('preference').textContent).toBe('off')
    expect(screen.getByTestId('enabled').textContent).toBe('false')
  })
})
