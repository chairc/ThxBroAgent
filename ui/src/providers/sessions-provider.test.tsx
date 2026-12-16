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
import { render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { SessionsProvider, useSessions } from './sessions-provider'

const mocks = vi.hoisted(() => ({
  can: vi.fn<(code: string) => boolean>(() => true),
  getSessions: vi.fn(),
  streamSessions: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  usePathname: () => '/',
  useRouter: () => ({ push: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: mocks.can }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => ({ background_completion_notify: false }),
}))

vi.mock('@/lib/api', () => {
  class ApiError extends Error {
    code: number
    constructor(message: string, code: number) {
      super(message)
      this.code = code
    }
  }
  return {
    ApiError,
    sessionApi: {
      getSessions: mocks.getSessions,
      streamSessions: mocks.streamSessions,
      deleteSession: vi.fn(),
      updateTitle: vi.fn(),
      batchDeleteSessions: vi.fn(),
    },
  }
})

function Probe() {
  const { sessions, loading } = useSessions()
  return <div>state:{sessions.length}:{String(loading)}</div>
}

/** 渲染会话 Provider 探针 */
function renderProvider() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <SessionsProvider>
        <Probe />
      </SessionsProvider>
    </I18nProvider>,
  )
}

describe('SessionsProvider 任务权限门控', () => {
  beforeEach(() => {
    mocks.can.mockReset()
    mocks.getSessions.mockReset()
    mocks.streamSessions.mockReset()
    mocks.getSessions.mockResolvedValue({ sessions: [] })
    mocks.streamSessions.mockReturnValue(vi.fn())
  })

  it('无任务读码时不请求列表与 SSE', () => {
    mocks.can.mockReturnValue(false)
    renderProvider()

    expect(screen.getByText('state:0:false')).toBeInTheDocument()
    expect(mocks.getSessions).not.toHaveBeenCalled()
    expect(mocks.streamSessions).not.toHaveBeenCalled()
  })

  it('有任务读码时拉取会话列表并建立 SSE', async () => {
    mocks.can.mockReturnValue(true)
    renderProvider()

    await waitFor(() => expect(mocks.getSessions).toHaveBeenCalledTimes(1))
    expect(mocks.streamSessions).toHaveBeenCalledTimes(1)
  })
})
