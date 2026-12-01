import { describe, expect, it, beforeEach } from 'vitest'
import { render } from '@testing-library/react'
import { ChatMessage } from './chat-message'
import { MotionProvider } from '@/providers/motion-provider'
import { MOTION_STORAGE_KEY } from '@/lib/ui/motion'
import type { TimelineItem } from '@/lib/session/session-events'

/** 最小用户消息时间线项（仅覆盖 ChatMessage 用户分支读取的字段） */
const userItem = {
  kind: 'user',
  id: 'user-1',
  data: { role: 'user', message: '你好' },
  usedSkills: [],
} as unknown as TimelineItem

describe('ChatMessage 动效开关', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('开启时用户消息带入场动效类', () => {
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'on')
    const { container } = render(
      <MotionProvider>
        <ChatMessage item={userItem} />
      </MotionProvider>,
    )
    expect(container.querySelector('.motion-message-user')).not.toBeNull()
  })

  it('关闭时不追加任何动效类', () => {
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'off')
    const { container } = render(
      <MotionProvider>
        <ChatMessage item={userItem} />
      </MotionProvider>,
    )
    expect(container.querySelector('.motion-message-user')).toBeNull()
    expect(container.querySelector('[class*="motion-"]')).toBeNull()
  })
})
