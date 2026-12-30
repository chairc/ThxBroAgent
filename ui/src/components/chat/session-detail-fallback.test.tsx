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

import type { ComponentProps } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import type { TimelineItem } from '@/lib/session/session-events'
import { SessionDetailFallback } from './session-detail-fallback'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/components/chat/chat-message', () => ({
  ChatMessage: ({ item }: { item: TimelineItem }) => (
    <div data-testid="chat-message">{item.id}</div>
  ),
}))

function renderFallback(props: Partial<ComponentProps<typeof SessionDetailFallback>> = {}) {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <SessionDetailFallback
        loading={false}
        error={null}
        initialTimeline={[]}
        onRetry={vi.fn()}
        onRelogin={vi.fn()}
        renderThinking={() => <div data-testid="thinking" />}
        {...props}
      />
    </I18nProvider>,
  )
}

describe('SessionDetailFallback', () => {
  it('加载中且带初始消息时渲染乐观时间线与思考指示器', () => {
    renderFallback({
      loading: true,
      hasInitialMessage: true,
      initialTimeline: [{ id: 'u1' } as unknown as TimelineItem],
    })
    expect(screen.getByTestId('chat-message').textContent).toBe('u1')
    expect(screen.getByTestId('thinking')).toBeTruthy()
  })

  it('加载中且无初始消息时渲染居中加载文案', () => {
    renderFallback({ loading: true })
    expect(screen.getByText('加载中...')).toBeTruthy()
    expect(screen.queryByTestId('thinking')).toBeNull()
  })

  it('加载失败时展示错误信息并触发重试与重新登录', () => {
    const onRetry = vi.fn()
    const onRelogin = vi.fn()
    renderFallback({ error: new Error('boom'), onRetry, onRelogin })
    expect(screen.getByRole('alert')).toBeTruthy()
    expect(screen.getByText('boom')).toBeTruthy()
    fireEvent.click(screen.getByText('重试'))
    fireEvent.click(screen.getByText('重新登录'))
    expect(onRetry).toHaveBeenCalledTimes(1)
    expect(onRelogin).toHaveBeenCalledTimes(1)
  })

  it('错误信息为空时回落到网络异常文案', () => {
    renderFallback({ error: new Error('') })
    expect(screen.getByText('网络连接失败，请检查网络设置')).toBeTruthy()
  })

  it('无加载与错误时展示会话不存在占位', () => {
    renderFallback()
    expect(screen.getByText('未找到该任务')).toBeTruthy()
  })
})
