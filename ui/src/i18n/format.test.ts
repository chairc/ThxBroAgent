import { describe, expect, it } from 'vitest'
import { formatNumber } from './format'

describe('formatNumber', () => {
  it('按语言使用千位分隔', () => {
    expect(formatNumber(1234567, 'en-US')).toBe('1,234,567')
    expect(formatNumber(1234567, 'zh-CN')).toBe('1,234,567')
  })

  it('透传 Intl 选项', () => {
    expect(formatNumber(1234.5, 'en-US', { minimumFractionDigits: 2 })).toBe('1,234.50')
    expect(formatNumber(0.256, 'zh-CN', { style: 'percent', maximumFractionDigits: 0 })).toBe('26%')
  })
})
