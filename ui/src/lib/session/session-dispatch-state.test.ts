import { describe, expect, it } from 'vitest'
import { shouldInterruptBeforeSend } from './session-dispatch-state'

describe('shouldInterruptBeforeSend', () => {
  it('排队模式恒不打断, 保持既有入队语义', () => {
    expect(shouldInterruptBeforeSend({ status: 'running', sendMode: 'queue' })).toBe(false)
    expect(shouldInterruptBeforeSend({ status: 'pending', sendMode: 'queue' })).toBe(false)
    expect(shouldInterruptBeforeSend({ status: null, sendMode: 'queue' })).toBe(false)
  })

  it('立即发送在运行中/准备中打断当前轮', () => {
    expect(shouldInterruptBeforeSend({ status: 'running', sendMode: 'immediate' })).toBe(true)
    expect(shouldInterruptBeforeSend({ status: 'pending', sendMode: 'immediate' })).toBe(true)
  })

  it('立即发送在空闲/等待输入/已完成时退化为普通发送', () => {
    expect(shouldInterruptBeforeSend({ status: 'completed', sendMode: 'immediate' })).toBe(false)
    expect(shouldInterruptBeforeSend({ status: 'waiting', sendMode: 'immediate' })).toBe(false)
    expect(shouldInterruptBeforeSend({ status: null, sendMode: 'immediate' })).toBe(false)
  })
})
