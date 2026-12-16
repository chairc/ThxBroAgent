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
import { render, screen } from '@testing-library/react'

import { MOTION_STORAGE_KEY } from '@/lib/ui/motion'
import { MotionProvider } from '@/providers/motion-provider'
import { RefreshableContent } from './refreshable-content'

describe('RefreshableContent 动效开关', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('动效开启时展示毛玻璃遮罩与旋转加载圈', () => {
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'on')
    const { container } = render(
      <MotionProvider>
        <RefreshableContent refreshing>
          <p>内容</p>
        </RefreshableContent>
      </MotionProvider>,
    )

    expect(screen.getByRole('status')).toBeTruthy()
    expect(container.querySelector('.backdrop-blur-sm')).not.toBeNull()
    expect(container.querySelector('.animate-spin')).not.toBeNull()
  })

  it('动效关闭时不渲染遮罩、加载圈与交互禁用', () => {
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'off')
    const { container } = render(
      <MotionProvider>
        <RefreshableContent refreshing>
          <p>内容</p>
        </RefreshableContent>
      </MotionProvider>,
    )

    expect(screen.queryByRole('status')).toBeNull()
    expect(container.querySelector('.backdrop-blur-sm')).toBeNull()
    expect(container.querySelector('.animate-spin')).toBeNull()
    expect(container.querySelector('.pointer-events-none')).toBeNull()
    expect(screen.getByText('内容')).toBeTruthy()
  })
})
