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
import { render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { TaskManagementPanel } from './task-management-panel'

const mocks = vi.hoisted(() => ({
  can: vi.fn<(code: string) => boolean>(() => true),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: mocks.can }),
}))

vi.mock('@/components/ui/sidebar', () => ({
  SidebarTrigger: () => null,
  HEADER_SIDEBAR_TRIGGER_CLASS: '',
}))

vi.mock('./scheduled-task-list', () => ({
  ScheduledTaskList: ({ canWrite }: { canWrite: boolean }) => (
    <div>scheduled:{String(canWrite)}</div>
  ),
}))
vi.mock('./execution-history-list', () => ({
  ExecutionHistoryList: ({ canWrite }: { canWrite: boolean }) => (
    <div>history:{String(canWrite)}</div>
  ),
}))
vi.mock('./template-task-list', () => ({
  TemplateTaskList: ({ canWrite }: { canWrite: boolean }) => (
    <div>template:{String(canWrite)}</div>
  ),
}))
vi.mock('./routine-list', () => ({
  RoutineList: ({ canWrite }: { canWrite: boolean }) => (
    <div>routine:{String(canWrite)}</div>
  ),
}))

/** 渲染自动化面板 */
function renderPanel() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <TaskManagementPanel />
    </I18nProvider>,
  )
}

describe('TaskManagementPanel 权限门控', () => {
  beforeEach(() => {
    mocks.can.mockReset()
  })

  it('无自动化读码时不挂载子视图并提示无权限', () => {
    mocks.can.mockReturnValue(false)
    renderPanel()

    expect(screen.getByText('暂无访问该页面的权限。')).toBeInTheDocument()
    expect(screen.queryByText(/scheduled:/)).toBeNull()
  })

  it('仅有读码时子视图只读并展示只读提示', () => {
    mocks.can.mockImplementation((code: string) => code === 'asset.automation.read')
    renderPanel()

    expect(screen.getByText('只读模式：可查看内容，不可进行修改操作。')).toBeInTheDocument()
    expect(screen.getByText('scheduled:false')).toBeInTheDocument()
  })

  it('读写码齐备时子视图可写', () => {
    mocks.can.mockReturnValue(true)
    renderPanel()

    expect(screen.queryByText('只读模式：可查看内容，不可进行修改操作。')).toBeNull()
    expect(screen.getByText('scheduled:true')).toBeInTheDocument()
  })
})
