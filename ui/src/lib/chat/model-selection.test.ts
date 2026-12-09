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
