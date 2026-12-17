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
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { ThemeStyleProvider } from '@/providers/theme-style-provider'
import { THEME_ATTR, THEME_STORAGE_KEY } from '@/lib/ui/theme-registry'

/** jsdom 无 Radix 菜单实现：用最小替身保留 radio 语义与选中回调（事件委托到组） */
vi.mock('@/components/ui/dropdown-menu', async () => {
  const { Children, cloneElement, isValidElement } = await import('react')
  const Pass = ({ children }: { children?: ReactNode }) => <div>{children}</div>
  return {
    DropdownMenu: Pass,
    DropdownMenuTrigger: Pass,
    DropdownMenuContent: Pass,
    DropdownMenuLabel: Pass,
    DropdownMenuSeparator: () => <hr />,
    DropdownMenuRadioGroup: ({
      children,
      value,
      onValueChange,
    }: {
      children?: ReactNode
      value?: string
      onValueChange?: (value: string) => void
    }) => (
      <div
        role="radiogroup"
        data-value={value}
        onClick={(event) => {
          const item = (event.target as HTMLElement).closest('[data-item-value]')
          const itemValue = item?.getAttribute('data-item-value')
          if (itemValue) onValueChange?.(itemValue)
        }}
      >
        {Children.map(children, (child) => {
          if (!isValidElement<{ value?: string }>(child)) return child
          return cloneElement(child, { 'aria-checked': String(child.props.value === value) })
        })}
      </div>
    ),
    DropdownMenuRadioItem: ({
      children,
      value,
      'aria-checked': ariaChecked,
    }: {
      children?: ReactNode
      value?: string
      'aria-checked'?: boolean | string
    }) => (
      <button
        type="button"
        role="menuitemradio"
        aria-checked={ariaChecked}
        data-item-value={value}
      >
        {children}
      </button>
    ),
  }
})

const { ThemeStyleMenuItems, ThemeToggle } = await import('./theme-toggle')

describe('ThemeStyleMenuItems', () => {
  beforeEach(() => {
    window.localStorage.clear()
    document.documentElement.removeAttribute(THEME_ATTR)
    document.documentElement.className = ''
  })

  it('渲染四套风格并默认选中石墨', () => {
    render(
      <ThemeStyleProvider>
        <ThemeStyleMenuItems />
      </ThemeStyleProvider>,
    )

    const group = screen.getByRole('radiogroup')
    expect(group.getAttribute('data-value')).toBe('graphite')
    const items = screen.getAllByRole('menuitemradio')
    expect(items).toHaveLength(4)
    expect(items.filter((item) => item.getAttribute('aria-checked') === 'true')).toHaveLength(1)
    expect(screen.getByText('主题风格')).toBeInTheDocument()
  })

  it('选择风格写入 data-theme 并持久化', () => {
    render(
      <ThemeStyleProvider>
        <ThemeStyleMenuItems />
      </ThemeStyleProvider>,
    )

    act(() => {
      fireEvent.click(screen.getByRole('menuitemradio', { name: '墨韵' }))
    })

    expect(document.documentElement.getAttribute(THEME_ATTR)).toBe('ink')
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('ink')
    expect(screen.getByRole('radiogroup').getAttribute('data-value')).toBe('ink')
  })

  it('主题菜单同时提供明暗三态、主题风格与动效开关', () => {
    render(
      <ThemeStyleProvider>
        <ThemeToggle />
      </ThemeStyleProvider>,
    )

    expect(screen.getByText('跟随系统')).toBeInTheDocument()
    expect(screen.getByText('浅色')).toBeInTheDocument()
    expect(screen.getByText('深色')).toBeInTheDocument()
    expect(screen.getByText('主题风格')).toBeInTheDocument()
    expect(screen.getByText('界面动效')).toBeInTheDocument()
  })
})
