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
import { playContentEnter, playPanelEnter } from './motion-transition'

/** 记录 animate 调用的桩, 返回动画句柄占位对象 */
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

/** 读取桩收到的关键帧与时长/缓动 */
function lastCall(animate: ReturnType<typeof stubAnimate>) {
  const call = animate.mock.calls.at(-1)
  if (!call) throw new Error('animate 未被调用')
  return {
    frames: call[0] as Keyframe[],
    timing: call[1] as KeyframeAnimationOptions,
  }
}

afterEach(() => {
  // 恢复 jsdom 原始状态(默认没有 Web Animations)
  Reflect.deleteProperty(Element.prototype, 'animate')
  vi.restoreAllMocks()
})

describe('动效切换工具', () => {
  it('节点为空时不做任何事', () => {
    const animate = stubAnimate()

    expect(playContentEnter(null)).toBeNull()
    expect(playPanelEnter(null, 'left')).toBeNull()
    expect(animate).not.toHaveBeenCalled()
  })

  it('环境不支持 Web Animations 时静默跳过', () => {
    const node = document.createElement('div')

    expect(playContentEnter(node)).toBeNull()
    expect(playPanelEnter(node, 'right')).toBeNull()
  })

  it('内容区入场复用前台页面切换的时长与位移', () => {
    const animate = stubAnimate()
    const node = document.createElement('div')

    expect(playContentEnter(node)).not.toBeNull()

    const { frames, timing } = lastCall(animate)
    expect(frames).toEqual([
      { opacity: 0, transform: 'translateY(6px) scale(0.995)' },
      { opacity: 1, transform: 'translateY(0) scale(1)' },
    ])
    // jsdom 读不到 CSS 变量, 应回退到 globals.css 的默认值
    expect(timing).toEqual({ duration: 200, easing: 'ease-out' })
  })

  it('侧栏过渡按方向取正负位移并复用标准时长', () => {
    const animate = stubAnimate()
    const node = document.createElement('div')

    playPanelEnter(node, 'left')
    expect(lastCall(animate).frames).toEqual([
      { opacity: 0, transform: 'translateX(-8px)' },
      { opacity: 1, transform: 'translateX(0)' },
    ])
    expect(lastCall(animate).timing).toEqual({ duration: 200, easing: 'ease-out' })

    playPanelEnter(node, 'right')
    expect(lastCall(animate).frames[0]).toEqual({ opacity: 0, transform: 'translateX(8px)' })
  })

  it('优先读取元素上的动效 token', () => {
    const animate = stubAnimate()
    const node = document.createElement('div')
    vi.spyOn(window, 'getComputedStyle').mockReturnValue({
      getPropertyValue: (name: string) => {
        if (name === '--motion-duration-base') return '320ms'
        if (name === '--motion-ease-standard') return 'cubic-bezier(0.22, 1, 0.36, 1)'
        return ''
      },
    } as CSSStyleDeclaration)

    playContentEnter(node)

    expect(lastCall(animate).timing).toEqual({
      duration: 320,
      easing: 'cubic-bezier(0.22, 1, 0.36, 1)',
    })
  })
})
