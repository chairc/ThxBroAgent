import { beforeEach, describe, expect, it } from 'vitest'
import { describeQueuedEvent, formatDuration } from './session-events'
import { LOCALE_COOKIE } from '@/i18n/config'

/** 切换当前界面语言(通过 <html lang>, 与浏览器侧解析同源) */
function useLocale(locale: 'en-US' | 'zh-CN') {
  document.documentElement.lang = locale
}

describe('session-events 用户可见文案', () => {
  beforeEach(() => {
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    useLocale('en-US')
  })

  it('时长按英文输出', () => {
    expect(formatDuration(45)).toBe('45s')
    expect(formatDuration(200)).toBe('3m 20s')
    expect(formatDuration(120)).toBe('2m')
    expect(formatDuration(3900)).toBe('1h 5m')
    expect(formatDuration(7200)).toBe('2h')
  })

  it('时长按中文输出(与改造前逐字一致)', () => {
    useLocale('zh-CN')
    expect(formatDuration(45)).toBe('45秒')
    expect(formatDuration(200)).toBe('3分20秒')
    expect(formatDuration(120)).toBe('2分钟')
    expect(formatDuration(3900)).toBe('1小时5分')
    expect(formatDuration(7200)).toBe('2小时')
  })

  it('排队回执按语言输出', () => {
    expect(describeQueuedEvent({ position: 3 } as never)).toBe(
      'Queued after the current task (position 3)',
    )
    expect(describeQueuedEvent(null)).toBe('Queued after the current task')

    useLocale('zh-CN')
    expect(describeQueuedEvent({ position: 3 } as never)).toBe('已排到当前任务之后（第 3 位）')
    expect(describeQueuedEvent(null)).toBe('已排到当前任务之后')
  })
})
