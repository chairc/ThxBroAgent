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
