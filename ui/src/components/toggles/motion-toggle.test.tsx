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

import { describe, expect, it, beforeEach } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { MotionProvider } from '@/providers/motion-provider'
import { MotionToggle } from './motion-toggle'
import { MOTION_STORAGE_KEY } from '@/lib/ui/motion'

describe('MotionToggle', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('默认开启（跟随系统）并可通过开关关闭', () => {
    render(
      <MotionProvider>
        <MotionToggle />
      </MotionProvider>,
    )

    const control = screen.getByRole('switch', { name: '界面动效' })
    expect(control.getAttribute('data-state')).toBe('checked')

    fireEvent.click(control)

    expect(window.localStorage.getItem(MOTION_STORAGE_KEY)).toBe('off')
    expect(control.getAttribute('data-state')).toBe('unchecked')
    expect(document.documentElement.getAttribute('data-motion')).toBe('off')
  })

  it('关闭后再次点击恢复为强制开启', () => {
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'off')
    render(
      <MotionProvider>
        <MotionToggle />
      </MotionProvider>,
    )

    const control = screen.getByRole('switch', { name: '界面动效' })
    expect(control.getAttribute('data-state')).toBe('unchecked')

    fireEvent.click(control)

    expect(window.localStorage.getItem(MOTION_STORAGE_KEY)).toBe('on')
    expect(control.getAttribute('data-state')).toBe('checked')
  })
})
