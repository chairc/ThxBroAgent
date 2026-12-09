import { describe, expect, it, beforeEach, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { ChatMessage } from './chat-message'
import { MotionProvider } from '@/providers/motion-provider'
import { I18nProvider } from '@/i18n/provider'
import { MOTION_STORAGE_KEY } from '@/lib/ui/motion'
import type { TimelineItem } from '@/lib/session/session-events'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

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

describe('ChatMessage 模型徽标', () => {
  /** 带轮次模型元数据的助手消息 */
  const assistantItem = {
    kind: 'assistant',
    id: 'assistant-1',
    data: {
      role: 'assistant',
      message: '回答',
      is_final: true,
      model_id: 'm1',
      model_name: 'gpt-4o',
      model_scope: 'official',
    },
  } as unknown as TimelineItem

  it('选择器开启时展示本轮模型名', () => {
    render(
      <I18nProvider initialLocale="zh-CN">
        <ChatMessage item={assistantItem} uiFeatures={{ failureCard: true, modelChatSelector: true }} />
      </I18nProvider>,
    )
    expect(screen.getByText('gpt-4o')).toBeInTheDocument()
  })

  it('选择器关闭或无模型信息时不渲染徽标', () => {
    const { container } = render(
      <I18nProvider initialLocale="zh-CN">
        <ChatMessage item={assistantItem} uiFeatures={{ failureCard: true, modelChatSelector: false }} />
      </I18nProvider>,
    )
    expect(container.textContent).not.toContain('gpt-4o')
  })
})
