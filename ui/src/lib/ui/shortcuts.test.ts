import { describe, expect, it } from 'vitest'
import { HOTKEY_MORE, HOTKEY_ROUTE_MAP, SHORTCUT_ENTRIES } from './shortcuts'

describe('shortcuts', () => {
  it('展示清单覆盖全部有目标路由的字母与「更多」', () => {
    const letters = SHORTCUT_ENTRIES.map((entry) => entry.letter)

    expect(letters).toContain(HOTKEY_MORE)
    for (const letter of Object.keys(HOTKEY_ROUTE_MAP)) {
      expect(letters).toContain(letter)
    }
  })

  it('展示清单字母不重复', () => {
    const letters = SHORTCUT_ENTRIES.map((entry) => entry.letter)

    expect(new Set(letters).size).toBe(letters.length)
  })
})
