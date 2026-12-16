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

import { describe, expect, it, vi } from 'vitest'

import { runSequential } from './batch'

describe('runSequential', () => {
  it('逐个执行并汇总成功与失败', async () => {
    const order: number[] = []
    const result = await runSequential([1, 2, 3], async (item) => {
      order.push(item)
      if (item === 2) throw new Error('boom')
      return item
    })

    expect(order).toEqual([1, 2, 3])
    expect(result.succeeded).toEqual([1, 3])
    expect(result.failed).toHaveLength(1)
    expect(result.failed[0].item).toBe(2)
  })

  it('空列表不执行动作', async () => {
    const action = vi.fn()
    const result = await runSequential([], action)
    expect(action).not.toHaveBeenCalled()
    expect(result).toEqual({ succeeded: [], failed: [] })
  })
})
