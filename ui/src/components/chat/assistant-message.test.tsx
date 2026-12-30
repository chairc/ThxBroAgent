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

import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { ChatMessage } from './chat-message'
import {
  resolveAssistantDisplayText,
  resolveAssistantIdentity,
  resolveAssistantModelBadge,
  resolveExtractSkillPrompt,
  type AssistantTimelineItem,
} from './assistant-message'
import { MotionProvider } from '@/providers/motion-provider'
import { I18nProvider } from '@/i18n/provider'
import type { ChatMessage as ChatMessageData } from '@/lib/api/types'
import type { TimelineItem } from '@/lib/session/session-events'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

/** 构造助手消息数据(仅赋值被测字段, 其余按时间线真实降级路径缺省) */
function assistantData(overrides: Partial<ChatMessageData> & Record<string, unknown> = {}): ChatMessageData {
  return { role: 'assistant', message: '回答', ...overrides } as unknown as ChatMessageData
}

/** 构造助手时间线项 */
function assistantItem(
  overrides: Partial<ChatMessageData> & Record<string, unknown> = {},
  suggestExtract?: boolean,
): AssistantTimelineItem {
  return {
    kind: 'assistant',
    id: 'assistant-1',
    data: assistantData(overrides),
    suggestExtract,
  } as unknown as AssistantTimelineItem
}

/** 在真实 Provider 下渲染单条助手消息 */
function renderAssistant(item: TimelineItem, props: Record<string, unknown> = {}) {
  return render(
    <I18nProvider initialLocale="zh-CN" i18nEnabled>
      <MotionProvider>
        <ChatMessage item={item} {...props} />
      </MotionProvider>
    </I18nProvider>,
  )
}

describe('resolveAssistantIdentity', () => {
  it('去除首尾空白并识别失败态', () => {
    const identity = resolveAssistantIdentity(
      assistantData({
        bot_name: '  研究助手  ',
        bot_avatar_url: ' https://example.com/a.png ',
        bot_status: 'failed',
        bot_error: ' 超时 ',
      }),
    )
    expect(identity).toEqual({
      botName: '研究助手',
      botAvatar: 'https://example.com/a.png',
      botFailed: true,
      botError: '超时',
    })
  })

  it('非字符串字段降级为空串且默认非失败', () => {
    const identity = resolveAssistantIdentity(
      assistantData({ bot_name: 123, bot_avatar_url: null, bot_error: undefined }),
    )
    expect(identity).toEqual({
      botName: '',
      botAvatar: '',
      botFailed: false,
      botError: '',
    })
  })
})

describe('resolveAssistantDisplayText', () => {
  it('非失败态忽略失败原因直接使用正文', () => {
    const identity = resolveAssistantIdentity(assistantData({ bot_name: 'bot', bot_error: '原因' }))
    expect(resolveAssistantDisplayText('正文', identity, '兜底')).toBe('正文')
  })

  it('失败态按失败原因、正文、兜底文案依次回落', () => {
    const withReason = resolveAssistantIdentity(assistantData({ bot_status: 'failed', bot_error: '原因' }))
    const withMessage = resolveAssistantIdentity(assistantData({ bot_status: 'failed' }))
    const empty = resolveAssistantIdentity(assistantData({ bot_status: 'failed' }))
    expect(resolveAssistantDisplayText('正文', withReason, '兜底')).toBe('原因')
    expect(resolveAssistantDisplayText('正文', withMessage, '兜底')).toBe('正文')
    expect(resolveAssistantDisplayText('', empty, '兜底')).toBe('兜底')
  })
})

describe('resolveAssistantModelBadge', () => {
  it('开关开启且模型名为字符串时返回去空白徽标', () => {
    expect(resolveAssistantModelBadge(assistantData({ model_name: ' gpt-4o ' }), true)).toBe('gpt-4o')
  })

  it('开关关闭、模型名缺失或空白时不渲染徽标', () => {
    expect(resolveAssistantModelBadge(assistantData({ model_name: 'gpt-4o' }), false)).toBeUndefined()
    expect(resolveAssistantModelBadge(assistantData({ model_name: 'gpt-4o' }), undefined)).toBeUndefined()
    expect(resolveAssistantModelBadge(assistantData({ model_name: 42 }), true)).toBeUndefined()
    expect(resolveAssistantModelBadge(assistantData({ model_name: '   ' }), true)).toBeUndefined()
  })
})

describe('resolveExtractSkillPrompt', () => {
  const longText = 'a'.repeat(40)

  it('无回调或非最终回答时不展示入口', () => {
    expect(resolveExtractSkillPrompt(assistantItem({ is_final: true, message: longText }), false)).toBe('none')
    expect(resolveExtractSkillPrompt(assistantItem({ is_final: false, message: longText }), true)).toBe('none')
  })

  it('后端判定值得沉淀时优先展示问询卡片', () => {
    expect(
      resolveExtractSkillPrompt(assistantItem({ is_final: true, message: longText }, true), true),
    ).toBe('suggested')
  })

  it('未触发自动判定时长回答保留手动入口, 短回答不展示', () => {
    expect(
      resolveExtractSkillPrompt(assistantItem({ is_final: true, message: longText }, false), true),
    ).toBe('manual')
    expect(
      resolveExtractSkillPrompt(assistantItem({ is_final: true, message: `${'a'.repeat(39)}  ` }, false), true),
    ).toBe('none')
  })
})

describe('ChatMessage 助手消息渲染', () => {
  it('群聊 Bot 失败无原因时展示兜底文案', () => {
    renderAssistant(
      assistantItem({
        bot_name: 'BotA',
        bot_status: 'failed',
        message: '',
      }, false),
    )
    expect(screen.getByRole('alert').textContent).toContain('成员「BotA」执行失败')
    expect(screen.getByRole('alert').textContent).toContain('成员执行失败（未返回原因）')
    expect(screen.getByText('执行失败')).toBeInTheDocument()
  })

  it('后端判定值得沉淀时展示问询卡片并回调当前项', () => {
    const item = assistantItem({ is_final: true, message: '最终回答' }, true)
    const onExtractSkill = vi.fn()
    renderAssistant(item, { onExtractSkill })
    fireEvent.click(screen.getByRole('button', { name: '提炼为技能' }))
    expect(onExtractSkill).toHaveBeenCalledWith(item)
  })

  it('长回答未触发自动判定时保留手动存为技能入口', () => {
    const item = assistantItem({ is_final: true, message: 'b'.repeat(40) }, false)
    const onExtractSkill = vi.fn()
    renderAssistant(item, { onExtractSkill })
    const button = screen.getByRole('button', { name: '存为技能' })
    fireEvent.click(button)
    expect(onExtractSkill).toHaveBeenCalledWith(item)
  })
})
