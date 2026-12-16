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
import { act, renderHook } from '@testing-library/react'

import { useRowSelection } from './use-row-selection'

describe('useRowSelection', () => {
  it('单选切换与计数', () => {
    const { result } = renderHook(() => useRowSelection())

    act(() => result.current.toggle('a'))
    act(() => result.current.toggle('b'))
    expect(result.current.count).toBe(2)
    expect(result.current.isSelected('a')).toBe(true)

    act(() => result.current.toggle('a'))
    expect(result.current.isSelected('a')).toBe(false)
    expect(result.current.count).toBe(1)
  })

  it('全选与取消全选只影响给定 id', () => {
    const { result } = renderHook(() => useRowSelection())

    act(() => result.current.toggleAll(['a', 'b', 'c'], true))
    expect(result.current.count).toBe(3)

    act(() => result.current.toggleAll(['a', 'b'], false))
    expect(result.current.count).toBe(1)
    expect(result.current.isSelected('c')).toBe(true)
  })

  it('清空选择', () => {
    const { result } = renderHook(() => useRowSelection())
    act(() => result.current.toggleAll(['a', 'b'], true))
    act(() => result.current.clear())
    expect(result.current.count).toBe(0)
  })
})
