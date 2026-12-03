import { beforeEach, describe, expect, it } from 'vitest'
import { describeQueuedEvent, eventsToTimeline, formatDuration } from './session-events'
import type { TimelineItem } from './session-events'
import type { SSEEventData } from '@/lib/api/types'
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

describe('eventsToTimeline 轮次文件隔离', () => {
  /** 构造带附件的助手最终消息(与后端最终答案事件同形) */
  const finalAssistant = (message: string, files: Array<[string, string]>) =>
    ({
      type: 'message',
      data: {
        role: 'assistant',
        message,
        is_final: true,
        attachments: files.map(([filename, filepath]) => ({
          file_id: filepath,
          filename,
          filepath,
        })),
      },
    }) as unknown as SSEEventData

  const userMessage = (message: string) =>
    ({ type: 'message', data: { role: 'user', message } }) as unknown as SSEEventData

  const assistantAttachmentItems = (events: SSEEventData[]) =>
    eventsToTimeline(events).filter(
      (it): it is Extract<TimelineItem, { kind: 'attachments' }> =>
        it.kind === 'attachments' && it.role === 'assistant',
    )

  it('后续轮次不重复展示历史轮次已出卡的交付附件', () => {
    const items = assistantAttachmentItems([
      userMessage('第一轮'),
      finalAssistant('第一轮交付', [
        ['海外VPS指南.html', '/home/ubuntu/海外VPS指南.html'],
      ]),
      userMessage('第二轮'),
      finalAssistant('第二轮交付', [
        ['Linode指南.html', '/home/ubuntu/Linode指南.html'],
        ['海外VPS指南.html', '/home/ubuntu/海外VPS指南.html'],
      ]),
    ])

    expect(items).toHaveLength(2)
    expect(items[0].files.map((f) => f.filename)).toEqual(['海外VPS指南.html'])
    expect(items[1].files.map((f) => f.filename)).toEqual(['Linode指南.html'])
  })

  it('本轮只重写历史同名文件且无新增文件时不渲染空附件行', () => {
    const items = assistantAttachmentItems([
      userMessage('第一轮'),
      finalAssistant('第一轮交付', [['报告.html', '/home/ubuntu/报告.html']]),
      userMessage('第二轮'),
      finalAssistant('第二轮交付', [['报告.html', '/home/ubuntu/报告.html']]),
    ])

    expect(items).toHaveLength(1)
    expect(items[0].files.map((f) => f.filename)).toEqual(['报告.html'])
  })
})
