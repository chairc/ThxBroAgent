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
import { SkillManager } from './skill-manager'

const mocks = vi.hoisted(() => ({
  can: vi.fn<(code: string) => boolean>(() => true),
  listSkills: vi.fn(),
  listMine: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    user: { user_id: 'u1', username: 'tester' },
    can: mocks.can,
  }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: false }),
}))

vi.mock('@/components/ui/sidebar', () => ({
  SidebarTrigger: () => null,
  HEADER_SIDEBAR_TRIGGER_CLASS: '',
}))

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}))

vi.mock('@/lib/api/skill-center', () => ({
  skillCenterApi: {
    listSkills: mocks.listSkills,
    listMine: mocks.listMine,
    getSkill: vi.fn(),
    listVersions: vi.fn(),
    listAssets: vi.fn(),
    install: vi.fn(),
    uninstall: vi.fn(),
    favorite: vi.fn(),
    unfavorite: vi.fn(),
    createSkill: vi.fn(),
    updateSkill: vi.fn(),
    deleteSkill: vi.fn(),
    submitReview: vi.fn(),
    parsePackage: vi.fn(),
    savePackage: vi.fn(),
    getVersion: vi.fn(),
    rollback: vi.fn(),
  },
}))

/** 渲染技能中心 */
function renderManager() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <SkillManager />
    </I18nProvider>,
  )
}

describe('SkillManager 权限门控', () => {
  beforeEach(() => {
    mocks.can.mockReset()
    mocks.listSkills.mockReset()
    mocks.listMine.mockReset()
    mocks.listSkills.mockResolvedValue({ skills: [], total: 0 })
    mocks.listMine.mockResolvedValue({ skills: [], total: 0 })
  })

  it('无技能读码时不请求并提示无权限', async () => {
    mocks.can.mockReturnValue(false)
    renderManager()

    expect(screen.getByText('暂无访问该页面的权限。')).toBeInTheDocument()
    await new Promise((resolve) => setTimeout(resolve, 320))
    expect(mocks.listSkills).not.toHaveBeenCalled()
  })

  it('仅有读码时只读展示并隐藏写入口', async () => {
    mocks.can.mockImplementation((code: string) => code === 'asset.skill.read')
    renderManager()

    await waitFor(() => expect(mocks.listSkills).toHaveBeenCalledTimes(1), { timeout: 2000 })
    expect(screen.getByText('只读模式：可查看内容，不可进行修改操作。')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /上传技能包/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /新建技能/ })).toBeNull()
  })

  it('读写码齐备时展示写入口', async () => {
    mocks.can.mockReturnValue(true)
    renderManager()

    await waitFor(() => expect(mocks.listSkills).toHaveBeenCalledTimes(1), { timeout: 2000 })
    expect(screen.getByRole('button', { name: /上传技能包/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /新建技能/ })).toBeInTheDocument()
  })
})
