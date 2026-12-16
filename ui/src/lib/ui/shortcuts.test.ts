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
