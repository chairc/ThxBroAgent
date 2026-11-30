import { describe, expect, it } from 'vitest'
import { messages as enUS } from './messages/en-US'

/** 中文字符与中文标点(源语言字典中不允许出现) */
const CJK_PATTERN = /[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]/

describe('源语言字典', () => {
  it('en-US 中不含中文字符', () => {
    const offenders = Object.entries(enUS).filter(([, value]) => CJK_PATTERN.test(value))

    expect(offenders).toEqual([])
  })
})
