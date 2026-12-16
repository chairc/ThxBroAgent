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
import { fireEvent, render, screen } from '@testing-library/react'
import { PanelChatFlow } from './panel-chat-flow'
import { I18nProvider } from '@/i18n/provider'
import {
  DEFAULT_CHAT_FLOW_PREFS,
  getChatFlowPrefs,
  setChatFlowPrefs,
} from '@/lib/ui/chat-flow-prefs'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

/** 渲染对话流面板(英文源文案, 便于按文案断言) */
function renderPanel() {
  return render(
    <I18nProvider initialLocale="en-US" i18nEnabled>
      <PanelChatFlow />
    </I18nProvider>,
  )
}

describe('PanelChatFlow', () => {
  beforeEach(() => {
    window.localStorage.clear()
    setChatFlowPrefs(DEFAULT_CHAT_FLOW_PREFS)
  })

  it('默认展示三项设置且取值等于改动前行为', () => {
    renderPanel()

    expect(screen.getByRole('heading', { name: 'Chat' })).toBeInTheDocument()
    expect(
      screen.getByRole('switch', { name: 'Show file change process' }),
    ).toHaveAttribute('aria-checked', 'true')
    expect(screen.getByRole('button', { name: 'Queue' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Compact' })).toHaveAttribute('aria-pressed', 'true')
    expect(
      screen.getByText('New messages wait and run in order after the current turn finishes.'),
    ).toBeInTheDocument()
  })

  it('切换开关与分段控件会写入本机偏好并更新说明', () => {
    renderPanel()

    fireEvent.click(screen.getByRole('switch', { name: 'Show file change process' }))
    expect(getChatFlowPrefs().autoOpenMachinePanel).toBe(false)

    fireEvent.click(screen.getByRole('button', { name: 'Send now' }))
    expect(getChatFlowPrefs().sendMode).toBe('immediate')
    expect(
      screen.getByText(
        'Sending interrupts the current turn and clears messages queued for this session.',
      ),
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Detailed' }))
    expect(getChatFlowPrefs().processDisplay).toBe('detailed')
    expect(
      screen.getByText('Running steps expand automatically so tool output is visible right away.'),
    ).toBeInTheDocument()
  })
})
