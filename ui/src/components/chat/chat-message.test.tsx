// Copyright 2026 ThxBro Contributors
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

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

describe('ChatMessage 反问候选答案', () => {
  /** 带 is_ask 与候选答案的助手提问 */
  const askItem = {
    kind: 'assistant',
    id: 'ask-1',
    data: {
      role: 'assistant',
      message: '您希望使用哪种格式？',
      is_ask: true,
      ask_options: ['PDF', 'Word'],
    },
  } as unknown as TimelineItem

  it('开关开启时渲染独立问答卡', () => {
    render(
      <I18nProvider initialLocale="zh-CN">
        <ChatMessage item={askItem} uiFeatures={{ failureCard: true, askUserOptions: true }} />
      </I18nProvider>,
    )

    expect(screen.getByText('需要你确认')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'PDF' })).toBeInTheDocument()
  })

  it('开关关闭时保持原正文渲染', () => {
    render(
      <I18nProvider initialLocale="zh-CN">
        <ChatMessage item={askItem} uiFeatures={{ failureCard: true, askUserOptions: false }} />
      </I18nProvider>,
    )

    expect(screen.queryByText('需要你确认')).toBeNull()
    expect(screen.queryByRole('button', { name: 'PDF' })).toBeNull()
    expect(screen.getByText('您希望使用哪种格式？')).toBeInTheDocument()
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
