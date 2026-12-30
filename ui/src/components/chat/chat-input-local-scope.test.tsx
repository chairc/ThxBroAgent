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

import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, renderHook, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { useChatLocalScope } from './chat-input-local-scope'

const mocks = vi.hoisted(() => ({
  getLocalNode: vi.fn(),
  requestLocalNodeDir: vi.fn(),
  updateKnowledge: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/lib/api/session', () => ({
  sessionApi: {
    getLocalNode: mocks.getLocalNode,
    requestLocalNodeDir: mocks.requestLocalNodeDir,
    updateKnowledge: mocks.updateKnowledge,
  },
}))

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))

function wrapper({ children }: { children: ReactNode }) {
  return <I18nProvider initialLocale="zh-CN">{children}</I18nProvider>
}

const originalUserAgent = navigator.userAgent

function setUserAgent(value: string) {
  Object.defineProperty(window.navigator, 'userAgent', {
    value,
    configurable: true,
  })
}

describe('useChatLocalScope', () => {
  beforeEach(() => {
    localStorage.clear()
    mocks.getLocalNode.mockReset()
    mocks.requestLocalNodeDir.mockReset()
    mocks.getLocalNode.mockResolvedValue({ online: false })
    setUserAgent(originalUserAgent)
  })

  afterEach(() => {
    setUserAgent(originalUserAgent)
  })

  it('浏览器端恢复会话已存作用域并持久化调整, 不提交本机偏好', () => {
    localStorage.setItem('app-scope-s1', JSON.stringify({ workspace: '/data/a', mode: 'confirm' }))
    const { result, unmount } = renderHook(({ sessionId }) => useChatLocalScope(sessionId, undefined), {
      initialProps: { sessionId: 's1' },
      wrapper,
    })

    expect(result.current.desktop).toBe(false)
    expect(result.current.scope).toEqual({ workspace: '/data/a', mode: 'confirm' })
    expect(result.current.buildLocalPrefs()).toBeUndefined()

    act(() => result.current.updateScope({ mode: 'auto' }))
    expect(result.current.scope).toEqual({ workspace: '/data/a', mode: 'auto' })
    expect(JSON.parse(localStorage.getItem('app-scope-s1') || 'null')).toEqual({
      workspace: '/data/a',
      mode: 'auto',
    })

    unmount()
  })

  it('切换会话时按新会话已存选择重置作用域', () => {
    localStorage.setItem('app-scope-s1', JSON.stringify({ workspace: '/data/a', mode: 'confirm' }))
    localStorage.setItem('app-scope-s2', JSON.stringify({ workspace: 'all', mode: 'readonly' }))
    const { result, rerender, unmount } = renderHook(
      ({ sessionId }) => useChatLocalScope(sessionId, undefined),
      { initialProps: { sessionId: 's1' }, wrapper },
    )

    act(() => rerender({ sessionId: 's2' }))
    expect(result.current.scope).toEqual({ workspace: 'all', mode: 'readonly' })

    unmount()
  })

  it('桌面端探测本机节点并在发送前生成作用域偏好', async () => {
    setUserAgent('Mozilla/5.0 App-Desktop')
    mocks.getLocalNode.mockResolvedValue({
      online: true,
      authorized_dirs: ['/data/a'],
      node_approval_mode: 'confirm',
    })
    const { result, unmount } = renderHook(() => useChatLocalScope(null, undefined), { wrapper })

    await waitFor(() => expect(result.current.nodeDirs).toEqual(['/data/a']))
    expect(result.current.nodeMode).toBe('confirm')

    act(() => result.current.updateScope({ workspace: '/data/a', mode: 'readonly' }))
    expect(result.current.buildLocalPrefs()).toEqual({
      local_approval_mode: 'readonly',
      local_workspace_dirs: ['/data/a'],
    })

    act(() => result.current.updateScope({ workspace: 'all', mode: '' }))
    expect(result.current.buildLocalPrefs()).toBeUndefined()

    unmount()
  })
})
