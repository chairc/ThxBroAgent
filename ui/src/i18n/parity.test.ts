import { describe, expect, it } from 'vitest'
import { messages as enUS } from './messages/en-US'
import { messages as zhCN } from './messages/zh-CN'

/** 递归收集叶子键路径 */
function collectKeys(value: Record<string, unknown>, prefix = ''): string[] {
  return Object.entries(value).flatMap(([key, child]) => {
    const path = prefix ? `${prefix}.${key}` : key
    if (child !== null && typeof child === 'object') {
      return collectKeys(child as Record<string, unknown>, path)
    }
    return [path]
  })
}

describe('字典一致性', () => {
  it('en-US 与 zh-CN 键集合完全一致', () => {
    const sourceKeys = collectKeys(enUS).sort()
    const targetKeys = collectKeys(zhCN).sort()

    expect(targetKeys).toEqual(sourceKeys)
  })
})
