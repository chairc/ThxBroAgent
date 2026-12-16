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
import { ScheduledTaskList } from './scheduled-task-list'

const mocks = vi.hoisted(() => ({
  list: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn() }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: false }),
}))

vi.mock('@/lib/api', () => ({
  scheduledTaskApi: {
    list: mocks.list,
    enable: vi.fn(),
    disable: vi.fn(),
    trigger: vi.fn(),
    delete: vi.fn(),
  },
}))

/** 渲染定时任务列表 */
function renderList(canWrite: boolean) {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <ScheduledTaskList canWrite={canWrite} />
    </I18nProvider>,
  )
}

describe('ScheduledTaskList 只读门控', () => {
  beforeEach(() => {
    mocks.list.mockReset()
    mocks.list.mockResolvedValue({ tasks: [] })
  })

  it('只读时不展示新建任务入口', async () => {
    renderList(false)

    await waitFor(() => expect(mocks.list).toHaveBeenCalled())
    expect(screen.queryByRole('button', { name: '新建任务' })).toBeNull()
  })

  it('可写时展示新建任务入口', async () => {
    renderList(true)

    await waitFor(() => expect(mocks.list).toHaveBeenCalled())
    expect(screen.getByRole('button', { name: '新建任务' })).toBeInTheDocument()
  })
})
