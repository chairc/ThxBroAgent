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

import { afterEach, describe, expect, it } from 'vitest'
import { modelSelectionKey, readModelChoice, writeModelChoice } from './model-selection'

describe('model-selection', () => {
  afterEach(() => {
    window.localStorage.clear()
  })

  it('按会话写入/读取模型记忆', () => {
    writeModelChoice('s1', 'm1')

    expect(readModelChoice('s1')).toBe('m1')
    expect(window.localStorage.getItem(modelSelectionKey('s1'))).toBe('m1')
    expect(readModelChoice('s2')).toBeNull()
  })

  it('传 null 清除该会话记忆', () => {
    writeModelChoice('s1', 'm1')
    writeModelChoice('s1', null)

    expect(readModelChoice('s1')).toBeNull()
    expect(window.localStorage.getItem(modelSelectionKey('s1'))).toBeNull()
  })

  it('空字符串视为未选择', () => {
    writeModelChoice('s1', '')

    expect(readModelChoice('s1')).toBeNull()
  })
})
