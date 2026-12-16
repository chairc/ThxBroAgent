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

import { afterEach, describe, expect, it, vi } from 'vitest'
import { runThemeTransition } from './theme-transition'

/** 模拟 View Transitions API（jsdom 无原生实现），回调立即执行并把主题写入 DOM */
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

describe('runThemeTransition', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    delete (document as { startViewTransition?: unknown }).startViewTransition
    delete (document.documentElement as { animate?: unknown }).animate
  })

  it('动效关闭时直接写入，不创建过渡快照', () => {
    const apply = vi.fn()
    const startViewTransition = stubViewTransition()

    runThemeTransition(apply, { animate: false })

    expect(apply).toHaveBeenCalledTimes(1)
    expect(startViewTransition).not.toHaveBeenCalled()
  })

  it('不支持 View Transitions 时回落为直接写入', () => {
    const apply = vi.fn()

    runThemeTransition(apply, { animate: true })

    expect(apply).toHaveBeenCalledTimes(1)
  })

  it('支持时新旧快照交叉淡化，新快照带轻微缩放回位', async () => {
    const apply = vi.fn()
    const animate = vi.fn()
    const startViewTransition = stubViewTransition()
    document.documentElement.animate = animate as unknown as typeof document.documentElement.animate

    runThemeTransition(apply, { animate: true })
    await Promise.resolve()

    expect(startViewTransition).toHaveBeenCalledTimes(1)
    expect(apply).toHaveBeenCalledTimes(1)
    expect(animate).toHaveBeenCalledWith(
      { opacity: [1, 0] },
      expect.objectContaining({ pseudoElement: '::view-transition-old(root)' }),
    )
    expect(animate).toHaveBeenCalledWith(
      { opacity: [0, 1], transform: [expect.stringMatching(/^scale\(1\.\d+\)$/), 'scale(1)'] },
      expect.objectContaining({ pseudoElement: '::view-transition-new(root)' }),
    )
  })
})
