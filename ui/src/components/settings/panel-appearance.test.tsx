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

import { beforeEach, describe, expect, it } from 'vitest'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { ThemeStyleProvider } from '@/providers/theme-style-provider'
import { THEME_ATTR, THEME_STORAGE_KEY } from '@/lib/ui/theme-registry'
import { PanelAppearance } from './panel-appearance'

function renderPanel() {
  return render(
    <ThemeStyleProvider>
      <PanelAppearance />
    </ThemeStyleProvider>,
  )
}

describe('PanelAppearance', () => {
  beforeEach(() => {
    window.localStorage.clear()
    document.documentElement.removeAttribute(THEME_ATTR)
    document.documentElement.className = ''
  })

  it('渲染明暗三态与四套主题风格，默认选中石墨且不写 data-theme', () => {
    renderPanel()

    expect(screen.getByRole('button', { name: '跟随系统' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '浅色' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '深色' })).toBeInTheDocument()

    const radios = screen.getAllByRole('radio')
    expect(radios).toHaveLength(4)
    expect(screen.getByRole('radio', { name: '石墨' }).getAttribute('aria-checked')).toBe('true')
    expect(document.documentElement.hasAttribute(THEME_ATTR)).toBe(false)
    // 每个色卡都带自己的 data-theme 作用域（含默认风格），否则色块会跟随页面当前主题
    expect(radios.map((radio) => radio.getAttribute(THEME_ATTR))).toEqual([
      'graphite',
      'azure',
      'ink',
      'aurora',
    ])
  })

  it('点击风格色卡写入 data-theme 并持久化，选中态随之更新', () => {
    renderPanel()

    act(() => {
      fireEvent.click(screen.getByRole('radio', { name: '澄蓝' }))
    })

    expect(document.documentElement.getAttribute(THEME_ATTR)).toBe('azure')
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('azure')
    expect(screen.getByRole('radio', { name: '澄蓝' }).getAttribute('aria-checked')).toBe('true')
    expect(screen.getByRole('radio', { name: '石墨' }).getAttribute('aria-checked')).toBe('false')
  })

  it('方向键在风格组内循环切换并选中', () => {
    renderPanel()
    const group = screen.getByRole('radiogroup', { name: '主题风格' })

    act(() => {
      fireEvent.keyDown(group, { key: 'ArrowRight' })
    })
    expect(document.documentElement.getAttribute(THEME_ATTR)).toBe('azure')

    act(() => {
      fireEvent.keyDown(group, { key: 'ArrowLeft' })
    })
    expect(document.documentElement.hasAttribute(THEME_ATTR)).toBe(false)
  })

  it('切换风格不触碰明暗模式的 .dark 类', () => {
    document.documentElement.classList.add('dark')
    renderPanel()

    act(() => {
      fireEvent.click(screen.getByRole('radio', { name: '极光' }))
    })

    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(document.documentElement.getAttribute(THEME_ATTR)).toBe('aurora')
  })
})
