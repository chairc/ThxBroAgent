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

import { useState, type ComponentProps } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import type { SkillItem } from '@/lib/api/skill-center'
import { SkillManagementDialogs, type EditingSkill } from './skill-management-dialogs'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: false }),
}))

type DialogsProps = ComponentProps<typeof SkillManagementDialogs>

const skill: SkillItem = {
  skill_id: 'skill-1',
  name: 'Alpha',
  description: '技能描述',
  category: '工具',
  tags: [],
  keywords: ['alpha', 'beta'],
  file_extensions: ['.md'],
  scope: 'system',
  owner_user_id: 'user-123456789',
  source_type: 'builtin',
  status: 'published',
  visibility: 'public',
  review_status: 'approved',
  enabled: true,
  current_version_no: 3,
  current_version_id: 'v1',
  source_session_id: '',
  source_message_id: '',
  stats: { uses: 0, tool_success_rate: 0, session_done_rate: 0, installs: 0, favorites: 0 },
  state: { installed: true, enabled: true, favorite: false },
  created_at: null,
  updated_at: null,
}

const editing: NonNullable<EditingSkill> = {
  skillId: 'skill-1',
  name: 'Alpha',
  scope: 'system',
  ownerUserId: 'user-123456789',
  description: '旧描述',
  category: '工具',
  keywords: 'alpha, beta',
  fileExtensions: '.md',
  content: '# 标题',
}

/** 构造弹窗集合默认属性 */
function createProps(overrides: Partial<DialogsProps> = {}): DialogsProps {
  const scopeNames: Record<string, string> = { personal: '个人', system: '系统' }
  const sourceNames: Record<string, string> = { builtin: '内置' }
  const statusNames: Record<string, string> = { published: '已发布' }
  return {
    editing: null,
    editLoading: false,
    saving: false,
    setEditing: vi.fn(),
    onSaveEdit: vi.fn(),
    detailTarget: null,
    setDetailTarget: vi.fn(),
    detail: null,
    detailAssets: [],
    detailLoading: false,
    onOpenEdit: vi.fn(),
    versionTarget: null,
    setVersionTarget: vi.fn(),
    versions: [],
    versionLoading: false,
    versionContent: {},
    onViewVersion: vi.fn(),
    onRollbackVersion: vi.fn(),
    onPublish: vi.fn(),
    report: null,
    setReport: vi.fn(),
    scopeLabel: (value: string) => scopeNames[value] ?? value,
    sourceLabel: (value: string) => sourceNames[value] ?? value,
    statusLabel: (value: string) => statusNames[value] ?? value,
    canManageSkill: vi.fn(() => true),
    ...overrides,
  }
}

/** 渲染技能管理弹窗集合并返回属性句柄 */
function renderDialogs(overrides: Partial<DialogsProps> = {}) {
  const props = createProps(overrides)
  render(
    <I18nProvider initialLocale="zh-CN">
      <SkillManagementDialogs {...props} />
    </I18nProvider>,
  )
  return props
}

describe('SkillManagementDialogs', () => {
  it('编辑弹窗展示表单与预览，字段编辑更新表单值，保存与取消转发状态变更', () => {
    const onSaveEdit = vi.fn()
    function EditDialogHarness() {
      const [current, setCurrent] = useState<EditingSkill>(editing)
      const props = createProps({ editing: current, setEditing: setCurrent, onSaveEdit })
      return (
        <I18nProvider initialLocale="zh-CN">
          <SkillManagementDialogs {...props} />
        </I18nProvider>
      )
    }
    render(<EditDialogHarness />)

    expect(screen.getByText('编辑技能 - Alpha')).toBeInTheDocument()
    expect(screen.getByText(/作用域: 系统；/)).toBeInTheDocument()
    expect(screen.getByText(/属主: user-123456789；/)).toBeInTheDocument()

    fireEvent.change(screen.getByDisplayValue('旧描述'), { target: { value: '新描述' } })
    expect(screen.getByDisplayValue('新描述')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    expect(onSaveEdit).toHaveBeenCalledTimes(1)
    fireEvent.click(screen.getByRole('button', { name: '取消' }))
    expect(screen.queryByText('编辑技能 - Alpha')).toBeNull()
  })

  it('编辑弹窗在正文为空时禁用保存并展示无内容占位，加载态隐藏表单', () => {
    renderDialogs({ editing: { ...editing, content: '   ' } })
    expect(screen.getByText('（无内容）')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '保存' })).toBeDisabled()
  })

  it('编辑弹窗加载态展示读取提示并隐藏表单', () => {
    renderDialogs({ editing, editLoading: true })
    expect(screen.getByText('读取技能详情...')).toBeInTheDocument()
    expect(screen.queryByDisplayValue('旧描述')).toBeNull()
  })

  it('详情弹窗展示标签、正文与资源清单，编辑按钮先关闭详情再打开编辑', () => {
    const detail: SkillItem = { ...skill, content: '# 正文', updated_at: null }
    const props = renderDialogs({
      detailTarget: detail,
      detail,
      detailAssets: [
        { relative_path: 'SKILL.md', media_type: 'text/markdown', content_hash: 'hash', size_bytes: 12 },
      ],
    })

    expect(screen.getByText('Alpha')).toBeInTheDocument()
    expect(screen.getByText('系统')).toBeInTheDocument()
    expect(screen.getByText('内置')).toBeInTheDocument()
    expect(screen.getByText('已发布')).toBeInTheDocument()
    expect(screen.getByText('alpha、beta')).toBeInTheDocument()
    expect(screen.getByText('资源清单（1）')).toBeInTheDocument()
    expect(screen.getByText(/SKILL\.md · 12 B/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '编辑' }))
    expect(props.setDetailTarget).toHaveBeenCalledWith(null)
    expect(props.onOpenEdit).toHaveBeenCalledWith(detail)
    expect(vi.mocked(props.setDetailTarget).mock.invocationCallOrder[0]).toBeLessThan(
      vi.mocked(props.onOpenEdit).mock.invocationCallOrder[0],
    )
  })

  it('详情弹窗无管理权限时不展示编辑入口', () => {
    renderDialogs({
      detailTarget: skill,
      detail: skill,
      canManageSkill: () => false,
    })
    expect(screen.queryByRole('button', { name: '编辑' })).toBeNull()
  })

  it('版本弹窗展示版本条目与正文，转发查看、回滚与发布操作', () => {
    const props = renderDialogs({
      versionTarget: skill,
      versions: [
        { version_id: 'v2', version_no: 2, change_note: '更新', review_status: 'draft', created_at: null },
      ],
      versionContent: { v2: '版本正文' },
    })

    expect(screen.getByText('版本历史 - Alpha')).toBeInTheDocument()
    expect(screen.getByText('v2')).toBeInTheDocument()
    expect(screen.getByText('更新')).toBeInTheDocument()
    expect(screen.getByText('版本正文')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '查看内容' }))
    expect(props.onViewVersion).toHaveBeenCalledWith('v2')
    fireEvent.click(screen.getByRole('button', { name: '设为当前版本' }))
    expect(props.onRollbackVersion).toHaveBeenCalledWith('v2')
    fireEvent.click(screen.getByRole('button', { name: '发布当前技能' }))
    expect(props.onPublish).toHaveBeenCalledTimes(1)
  })

  it('版本弹窗空列表展示空态，无管理权限时隐藏回滚与发布入口', () => {
    renderDialogs({
      versionTarget: skill,
      versions: [],
      canManageSkill: () => false,
    })
    expect(screen.getByText('暂无版本记录')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '发布当前技能' })).toBeNull()
  })

  it('导入报告弹窗展示格式化 JSON 并转发关闭操作', () => {
    const props = renderDialogs({ report: { imported: 2 } })
    expect(screen.getByText('技能迁移导入报告')).toBeInTheDocument()
    expect(screen.getByText(/"imported": 2/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '关闭' }))
    expect(props.setReport).toHaveBeenCalledWith(null)
  })
})
