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
import { TaskLedgerView } from './task-ledger-view'

const mocks = vi.hoisted(() => ({
  can: vi.fn<(code: string) => boolean>(() => true),
  getLedger: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: mocks.can }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: false }),
}))

vi.mock('@/components/ui/sidebar', () => ({
  SidebarTrigger: () => null,
  HEADER_SIDEBAR_TRIGGER_CLASS: '',
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => ({
    ledger_signals: false,
    session_origin_labels: false,
  }),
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
    taskLedgerApi: { getLedger: mocks.getLedger },
  }
})

/** 渲染任务总览 */
function renderView() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <TaskLedgerView />
    </I18nProvider>,
  )
}

const EMPTY_LEDGER = {
  running: [],
  recent: [],
  artifacts: [],
  counts: { active: 0, waiting: 0, recent: 0, artifacts: 0 },
}

describe('TaskLedgerView 权限门控', () => {
  beforeEach(() => {
    mocks.getLedger.mockReset()
    mocks.getLedger.mockResolvedValue(EMPTY_LEDGER)
    mocks.can.mockReset()
  })

  it('无任务总览读码时不请求并展示无权限提示', () => {
    mocks.can.mockReturnValue(false)
    renderView()

    expect(screen.getByText('暂无访问该页面的权限。')).toBeInTheDocument()
    expect(mocks.getLedger).not.toHaveBeenCalled()
  })

  it('有读码时拉取任务总览', async () => {
    mocks.can.mockReturnValue(true)
    renderView()

    await waitFor(() => expect(mocks.getLedger).toHaveBeenCalledTimes(1))
    expect(mocks.can).toHaveBeenCalledWith('asset.task.overview.read')
    expect(screen.queryByText('暂无访问该页面的权限。')).toBeNull()
  })
})
