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

import React from 'react'
import { beforeEach, describe, expect, it } from 'vitest'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { ThemeStyleProvider, useThemeStyle } from './theme-style-provider'
import { THEME_ATTR, THEME_STORAGE_KEY } from '@/lib/ui/theme-registry'

/** 子树渲染计数：在副作用中累加，用于断言切换风格不触发业务子树重渲染 */
const childRenders = { count: 0 }

const Child = React.memo(function Child() {
  React.useEffect(() => {
    childRenders.count += 1
  })
  return <span data-testid="child">child</span>
})

function Consumer() {
  const { themeId, setThemeId } = useThemeStyle()
  return (
    <div>
      <span data-testid="theme">{themeId}</span>
      <button type="button" onClick={() => setThemeId('azure')}>
        azure
      </button>
      <button type="button" onClick={() => setThemeId('graphite')}>
        graphite
      </button>
    </div>
  )
}

describe('ThemeStyleProvider', () => {
  beforeEach(() => {
    window.localStorage.clear()
    document.documentElement.removeAttribute(THEME_ATTR)
    document.documentElement.className = ''
    childRenders.count = 0
  })

  it('Provider 外使用 useThemeStyle 不抛错且为默认风格', () => {
    render(<Consumer />)
    expect(screen.getByTestId('theme').textContent).toBe('graphite')
  })

  it('默认不写 data-theme（关闭态与现状一致）', () => {
    render(
      <ThemeStyleProvider>
        <Consumer />
      </ThemeStyleProvider>,
    )
    expect(screen.getByTestId('theme').textContent).toBe('graphite')
    expect(document.documentElement.hasAttribute(THEME_ATTR)).toBe(false)
  })

  it('选择风格后写入属性并持久化，切回默认风格移除属性', () => {
    render(
      <ThemeStyleProvider>
        <Consumer />
      </ThemeStyleProvider>,
    )

    act(() => {
      fireEvent.click(screen.getByText('azure'))
    })
    expect(screen.getByTestId('theme').textContent).toBe('azure')
    expect(document.documentElement.getAttribute(THEME_ATTR)).toBe('azure')
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('azure')

    act(() => {
      fireEvent.click(screen.getByText('graphite'))
    })
    expect(document.documentElement.hasAttribute(THEME_ATTR)).toBe(false)
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('graphite')
  })

  it('读取已保存的风格，非法值回落默认且不写属性', () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, 'ink')
    const { unmount } = render(
      <ThemeStyleProvider>
        <Consumer />
      </ThemeStyleProvider>,
    )
    expect(screen.getByTestId('theme').textContent).toBe('ink')
    expect(document.documentElement.getAttribute(THEME_ATTR)).toBe('ink')
    unmount()

    window.localStorage.setItem(THEME_STORAGE_KEY, 'neon')
    document.documentElement.removeAttribute(THEME_ATTR)
    render(
      <ThemeStyleProvider>
        <Consumer />
      </ThemeStyleProvider>,
    )
    expect(screen.getByTestId('theme').textContent).toBe('graphite')
    expect(document.documentElement.hasAttribute(THEME_ATTR)).toBe(false)
  })

  it('切换风格不触碰明暗模式的 .dark 类', () => {
    document.documentElement.classList.add('dark')
    render(
      <ThemeStyleProvider>
        <Consumer />
      </ThemeStyleProvider>,
    )

    act(() => {
      fireEvent.click(screen.getByText('azure'))
    })
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(document.documentElement.getAttribute(THEME_ATTR)).toBe('azure')
  })

  it('切换风格不触发业务子树重渲染', () => {
    render(
      <ThemeStyleProvider>
        <Child />
        <Consumer />
      </ThemeStyleProvider>,
    )
    expect(childRenders.count).toBe(1)

    act(() => {
      fireEvent.click(screen.getByText('azure'))
    })
    expect(screen.getByTestId('theme').textContent).toBe('azure')
    expect(childRenders.count).toBe(1)
  })
})
