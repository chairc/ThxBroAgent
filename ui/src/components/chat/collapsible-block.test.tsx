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
import { render, screen } from '@testing-library/react'
import { CollapsibleBlock } from './collapsible-block'
import { MotionProvider } from '@/providers/motion-provider'
import { MOTION_STORAGE_KEY } from '@/lib/ui/motion'

describe('CollapsibleBlock 动效开关', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('开启时带折叠过渡标记', () => {
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'on')
    const { container } = render(
      <MotionProvider>
        <CollapsibleBlock expanded>
          <span>内容</span>
        </CollapsibleBlock>
      </MotionProvider>,
    )
    expect(container.querySelector('.motion-collapse')).not.toBeNull()
    expect(screen.getByText('内容')).toBeInTheDocument()
  })

  it('关闭时不追加折叠过渡标记', () => {
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'off')
    const { container } = render(
      <MotionProvider>
        <CollapsibleBlock expanded>
          <span>内容</span>
        </CollapsibleBlock>
      </MotionProvider>,
    )
    expect(container.querySelector('.motion-collapse')).toBeNull()
  })

  it('初始收起时不渲染内容', () => {
    const { container } = render(
      <MotionProvider>
        <CollapsibleBlock expanded={false}>
          <span>内容</span>
        </CollapsibleBlock>
      </MotionProvider>,
    )
    expect(container.textContent).toBe('')
  })
})
