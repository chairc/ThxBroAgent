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

import { describe, expect, it } from 'vitest'
import {
  DEFAULT_SHORTCUT_BINDINGS,
  SHORTCUT_BINDINGS_STORAGE_KEY,
  comboFromKeyboardEvent,
  formatCombo,
  getShortcutBindings,
  resetShortcutBindings,
  setShortcutBinding,
} from './shortcut-bindings'
import { SHORTCUT_ENTRIES } from './shortcuts'

/** 构造键盘事件(jsdom 的 KeyboardEvent 支持 code) */
function keyEvent(init: KeyboardEventInit): KeyboardEvent {
  return new KeyboardEvent('keydown', init)
}

describe('shortcut-bindings', () => {
  it('默认绑定覆盖全部展示项, 发送消息默认为 Enter', () => {
    expect(SHORTCUT_ENTRIES.map((entry) => entry.letter).sort()).toEqual(
      Object.keys(DEFAULT_SHORTCUT_BINDINGS).sort(),
    )
    expect(DEFAULT_SHORTCUT_BINDINGS.n).toBe('alt+n')
    expect(DEFAULT_SHORTCUT_BINDINGS.send).toBe('enter')
  })

  it('组合键展示为可读文案', () => {
    expect(formatCombo('alt+n')).toBe('Alt+N')
    expect(formatCombo('ctrl+shift+k')).toBe('Ctrl+Shift+K')
    expect(formatCombo('alt+arrowup')).toBe('Alt+↑')
    expect(formatCombo(null)).toBe('')
  })

  it('必须含修饰键才构成组合, 特殊键(Enter)可单独绑定', () => {
    expect(comboFromKeyboardEvent(keyEvent({ code: 'KeyN', key: 'n' }))).toBeNull()
    expect(comboFromKeyboardEvent(keyEvent({ code: 'KeyN', key: 'n', altKey: true }))).toBe('alt+n')
    expect(
      comboFromKeyboardEvent(keyEvent({ code: 'KeyK', key: 'K', ctrlKey: true, shiftKey: true })),
    ).toBe('ctrl+shift+k')
    expect(comboFromKeyboardEvent(keyEvent({ code: 'Enter', key: 'Enter' }))).toBe('enter')
    expect(comboFromKeyboardEvent(keyEvent({ code: 'Enter', key: 'Enter', shiftKey: true }))).toBe(
      'shift+enter',
    )
  })

  it('Esc 与 Tab 不作为可绑定键', () => {
    expect(comboFromKeyboardEvent(keyEvent({ code: 'Escape', key: 'Escape', altKey: true }))).toBeNull()
    expect(comboFromKeyboardEvent(keyEvent({ code: 'Tab', key: 'Tab', ctrlKey: true }))).toBeNull()
  })

  it('支持功能键与方向键', () => {
    expect(comboFromKeyboardEvent(keyEvent({ code: 'F5', key: 'F5', ctrlKey: true }))).toBe('ctrl+f5')
    expect(comboFromKeyboardEvent(keyEvent({ code: 'ArrowUp', key: 'ArrowUp', altKey: true }))).toBe(
      'alt+arrowup',
    )
  })

  it('写入绑定会持久化并清空占用同一组合的其他动作', () => {
    setShortcutBinding('k', 'ctrl+k')

    expect(getShortcutBindings().k).toBe('ctrl+k')
    expect(JSON.parse(localStorage.getItem(SHORTCUT_BINDINGS_STORAGE_KEY) ?? '{}')).toMatchObject({
      k: 'ctrl+k',
    })

    // j 抢占 ctrl+k 后, k 被清空
    setShortcutBinding('j', 'ctrl+k')
    expect(getShortcutBindings().j).toBe('ctrl+k')
    expect(getShortcutBindings().k).toBeNull()
  })

  it('清除绑定写入 null', () => {
    setShortcutBinding('a', null)

    expect(getShortcutBindings().a).toBeNull()
    expect(JSON.parse(localStorage.getItem(SHORTCUT_BINDINGS_STORAGE_KEY) ?? '{}')).toMatchObject({
      a: null,
    })
  })

  it('恢复默认键位回到初始绑定并清空存储差异', () => {
    setShortcutBinding('k', 'ctrl+k')

    resetShortcutBindings()

    expect(getShortcutBindings()).toEqual({ ...DEFAULT_SHORTCUT_BINDINGS })
    expect(JSON.parse(localStorage.getItem(SHORTCUT_BINDINGS_STORAGE_KEY) ?? '{}')).toEqual({})
  })
})
