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

import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render } from '@testing-library/react'
import { ChatMessage } from './chat-message'
import { MotionProvider } from '@/providers/motion-provider'
import { I18nProvider } from '@/i18n/provider'
import type { TimelineItem } from '@/lib/session/session-events'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

/** 构造步骤时间线项(含一个工具, 使折叠内容可展开) */
function stepItem(status: string): TimelineItem {
  return {
    kind: 'step',
    id: `step-${status}`,
    data: { id: `step-${status}`, description: '读取文件', status },
    tools: [{ name: 'file', function: 'read_file', args: { path: 'a.txt' }, status: 'calling' }],
  } as unknown as TimelineItem
}

/** 渲染单个步骤(折叠箭头 rotate-180 = 已展开) */
function renderStep(item: TimelineItem, autoExpandRunning: boolean) {
  return render(
    <I18nProvider initialLocale="en-US" i18nEnabled>
      <MotionProvider>
        <ChatMessage item={item} autoExpandRunning={autoExpandRunning} />
      </MotionProvider>
    </I18nProvider>,
  ).container
}

describe('ChatMessage 步骤展示模式', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('简洁模式(缺省): 执行中的步骤保持收起', () => {
    const container = renderStep(stepItem('calling'), false)

    expect(container.querySelector('svg.rotate-180')).toBeNull()
    expect(container.textContent).toContain('读取文件')
  })

  it('详细模式: 执行中的步骤自动展开工具明细', () => {
    const container = renderStep(stepItem('calling'), true)

    expect(container.querySelector('svg.rotate-180')).not.toBeNull()
  })

  it('详细模式: 已完成步骤仍自动收起', () => {
    const container = renderStep(stepItem('completed'), true)

    expect(container.querySelector('svg.rotate-180')).toBeNull()
  })
})
