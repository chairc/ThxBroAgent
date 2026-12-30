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
import type { PackageParseResult, SkillItem, SkillVersionItem } from '@/lib/api/skill-center'
import {
  SkillManagerDialogs,
  resolveReviewHintKey,
  type FormState,
  type SkillDetail,
} from './skill-manager-dialogs'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/components/markdown/markdown-content', () => ({
  MarkdownContent: ({ content }: { content: string }) => <div>{content}</div>,
}))

type DialogsProps = ComponentProps<typeof SkillManagerDialogs>

const skill: SkillItem = {
  skill_id: 'skill-1',
  name: 'Alpha',
  description: '技能描述',
  category: '工具',
  tags: [],
  keywords: [],
  file_extensions: [],
  scope: 'personal',
  owner_user_id: 'u1',
  source_type: 'user_created',
  status: 'published',
  visibility: 'private',
  review_status: 'draft',
  enabled: true,
  current_version_no: 2,
  current_version_id: 'v2',
  source_session_id: '',
  source_message_id: '',
  content: '# 正文',
  stats: { uses: 1, tool_success_rate: 0, session_done_rate: 0, installs: 2, favorites: 3 },
  state: { installed: false, enabled: true, favorite: false },
  created_at: null,
  updated_at: null,
}

const versions: SkillVersionItem[] = [
  {
    version_id: 'v1',
    skill_id: 'skill-1',
    version_no: 1,
    metadata: {},
    content_hash: 'h1',
    change_note: '首次创建',
    review_status: 'draft',
    created_at: null,
  },
  {
    version_id: 'v2',
    skill_id: 'skill-1',
    version_no: 2,
    metadata: {},
    content_hash: 'h2',
    change_note: '',
    review_status: 'draft',
    created_at: null,
  },
]

const detail: SkillDetail = {
  skill: { ...skill, review_status: 'rejected', review_reason: '缺少说明' },
  versions,
  assets: [
    { relative_path: 'SKILL.md', media_type: 'text/markdown', content_hash: 'h', size_bytes: 12 },
  ],
}

const emptyForm: FormState = {
  mode: 'create',
  name: '',
  description: '',
  content: '',
  category: '',
  tags: '',
}

const parsedResult: PackageParseResult = {
  valid: true,
  name: 'Alpha',
  description: '技能描述',
  category: '工具',
  tags: [],
  keywords: [],
  file_extensions: [],
  body: '',
  content: '',
  metadata: {},
  assets: [
    { relative_path: 'scripts/run.py', media_type: 'text/x-python', content_hash: 'h', size_bytes: 10 },
  ],
  errors: [],
  warnings: [],
}

/** 构造弹窗集合默认属性 */
function createProps(overrides: Partial<DialogsProps> = {}): DialogsProps {
  return {
    detail: null,
    detailLoading: false,
    detailVersionContent: {},
    canWrite: true,
    canManage: () => true,
    scopeLabels: { personal: '个人' },
    sourceLabels: { user_created: '用户创建' },
    reviewStatusLabels: { draft: '草稿', pending: '审核中', approved: '已通过', rejected: '已驳回' },
    statsLabel: () => '2 安装 · 3 收藏 · 1 次使用',
    onCloseDetail: vi.fn(),
    onLoadVersionContent: vi.fn(),
    onRollback: vi.fn(),
    onRequestReview: vi.fn(),
    form: null,
    saving: false,
    setForm: vi.fn(),
    onSubmitForm: vi.fn(),
    uploadOpen: false,
    uploadParsing: false,
    parsed: null,
    uploadSaving: false,
    setUploadOpen: vi.fn(),
    setUploadFiles: vi.fn(),
    setParsed: vi.fn(),
    onUploadPickFiles: vi.fn(),
    onUploadSave: vi.fn(),
    pendingDelete: null,
    deleting: false,
    setPendingDelete: vi.fn(),
    onConfirmDelete: vi.fn(),
    pendingReview: null,
    reviewSubmitting: false,
    setPendingReview: vi.fn(),
    onConfirmReview: vi.fn(),
    ...overrides,
  }
}

/** 渲染技能中心弹窗集合并返回属性句柄 */
function renderDialogs(overrides: Partial<DialogsProps> = {}) {
  const props = createProps(overrides)
  render(
    <I18nProvider initialLocale="zh-CN">
      <SkillManagerDialogs {...props} />
    </I18nProvider>,
  )
  return props
}

describe('resolveReviewHintKey', () => {
  it('按公开审核状态映射提示文案 key，未知或缺失回退草稿', () => {
    expect(resolveReviewHintKey('pending')).toBe('skills.manager.detail.hint.pending')
    expect(resolveReviewHintKey('approved')).toBe('skills.manager.detail.hint.approved')
    expect(resolveReviewHintKey('rejected')).toBe('skills.manager.detail.hint.rejected')
    expect(resolveReviewHintKey('draft')).toBe('skills.manager.detail.hint.draft')
    expect(resolveReviewHintKey('unknown')).toBe('skills.manager.detail.hint.draft')
    expect(resolveReviewHintKey(undefined)).toBe('skills.manager.detail.hint.draft')
  })
})

describe('SkillManagerDialogs 详情弹窗', () => {
  it('展示标签、正文、驳回原因、资源与版本，并转发查看/回滚/审核/关闭操作', () => {
    const props = renderDialogs({ detail, detailVersionContent: { v1: '旧版本正文' } })

    expect(screen.getByText('Alpha')).toBeInTheDocument()
    expect(screen.getByText('技能描述')).toBeInTheDocument()
    expect(screen.getByText('个人')).toBeInTheDocument()
    expect(screen.getByText('用户创建')).toBeInTheDocument()
    expect(screen.getAllByText('v2')).toHaveLength(2)
    expect(screen.getByText('2 安装 · 3 收藏 · 1 次使用')).toBeInTheDocument()
    expect(screen.getByText('已驳回')).toBeInTheDocument()
    expect(screen.getByText('驳回原因：缺少说明')).toBeInTheDocument()
    expect(screen.getByText('按驳回原因修改后可重新提交审核。')).toBeInTheDocument()
    expect(screen.getByText('# 正文')).toBeInTheDocument()
    expect(screen.getByText(/SKILL\.md · 12 B/)).toBeInTheDocument()
    expect(screen.getByText('首次创建')).toBeInTheDocument()
    expect(screen.getByText('—')).toBeInTheDocument()
    expect(screen.getByText('旧版本正文')).toBeInTheDocument()

    fireEvent.click(screen.getAllByRole('button', { name: '查看内容' })[0])
    expect(props.onLoadVersionContent).toHaveBeenCalledWith('skill-1', 'v1')

    fireEvent.click(screen.getByRole('button', { name: '回滚到此版本' }))
    expect(props.onRollback).toHaveBeenCalledWith('v1')

    fireEvent.click(screen.getByRole('button', { name: '提交公开审核' }))
    expect(props.onRequestReview).toHaveBeenCalledWith(detail.skill)

    fireEvent.click(screen.getByRole('button', { name: '关闭' }))
    expect(props.onCloseDetail).toHaveBeenCalledTimes(1)
  })

  it('审核中隐藏提交入口，无正文时展示占位，加载态展示加载文案', () => {
    renderDialogs({
      detail: { ...detail, skill: { ...detail.skill, review_status: 'pending', content: null } },
    })
    expect(screen.getByText('已提交，等待管理员审核；通过前仅你可见，请勿重复提交。')).toBeInTheDocument()
    expect(screen.getByText('（无正文）')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '提交公开审核' })).toBeNull()
  })

  it('无写码或无管理权限时隐藏提交与回滚入口', () => {
    renderDialogs({
      detail: { ...detail, skill: { ...detail.skill, review_status: 'draft' } },
      canWrite: false,
    })
    expect(screen.queryByRole('button', { name: '提交公开审核' })).toBeNull()
    expect(screen.queryByRole('button', { name: '回滚到此版本' })).toBeNull()
  })

  it('非属主查看时隐藏提交与回滚入口', () => {
    renderDialogs({
      detail: { ...detail, skill: { ...detail.skill, review_status: 'draft' } },
      canManage: () => false,
    })
    expect(screen.queryByRole('button', { name: '提交公开审核' })).toBeNull()
    expect(screen.queryByRole('button', { name: '回滚到此版本' })).toBeNull()
  })

  it('加载中展示加载文案且不渲染正文，detail 为空时不渲染弹窗', () => {
    const { unmount } = render(
      <I18nProvider initialLocale="zh-CN">
        <SkillManagerDialogs {...createProps({ detail, detailLoading: true })} />
      </I18nProvider>,
    )
    expect(screen.getByText('加载中…')).toBeInTheDocument()
    expect(screen.queryByText('# 正文')).toBeNull()
    unmount()

    renderDialogs({ detail: null })
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})

describe('SkillManagerDialogs 创建/编辑弹窗', () => {
  it('新建模式展示配额提示，字段编辑与提交/取消转发回调', () => {
    const setForm = vi.fn()
    const onSubmitForm = vi.fn()
    renderDialogs({ form: emptyForm, setForm, onSubmitForm })

    expect(screen.getByText('新建技能')).toBeInTheDocument()
    expect(screen.getByText(/个人技能上限 5 个/)).toBeInTheDocument()

    fireEvent.change(screen.getByPlaceholderText('技能名（小写字母/数字/连字符）'), {
      target: { value: 'alpha-skill' },
    })
    expect(setForm).toHaveBeenCalledWith({ ...emptyForm, name: 'alpha-skill' })

    fireEvent.click(screen.getByRole('button', { name: '保存技能' }))
    expect(onSubmitForm).toHaveBeenCalledTimes(1)

    fireEvent.click(screen.getByRole('button', { name: '取消' }))
    expect(setForm).toHaveBeenCalledWith(null)
  })

  it('编辑模式禁用技能名、隐藏配额提示并展示保存中状态', () => {
    renderDialogs({
      form: { ...emptyForm, mode: 'edit', skillId: 'skill-1', name: 'alpha' },
      saving: true,
    })
    expect(screen.getByText('编辑技能（新增版本）')).toBeInTheDocument()
    expect(screen.getByDisplayValue('alpha')).toBeDisabled()
    expect(screen.queryByText(/个人技能上限 5 个/)).toBeNull()
    expect(screen.getByRole('button', { name: '保存中…' })).toBeDisabled()
  })
})

describe('SkillManagerDialogs 上传技能包弹窗', () => {
  it('选择文件转发解析回调并清空 input 值', () => {
    const onUploadPickFiles = vi.fn()
    render(
      <I18nProvider initialLocale="zh-CN">
        <SkillManagerDialogs {...createProps({ uploadOpen: true, onUploadPickFiles })} />
      </I18nProvider>,
    )
    const input = document.querySelector('input[type="file"]') as HTMLInputElement
    const file = new File(['x'], 'skill.zip', { type: 'application/zip' })

    fireEvent.change(input, { target: { files: [file] } })

    expect(onUploadPickFiles).toHaveBeenCalledTimes(1)
    expect(onUploadPickFiles.mock.calls[0][0]).toEqual([file])
    expect(input.value).toBe('')
  })

  it('解析失败时展示错误与警告并禁用确认保存', () => {
    renderDialogs({
      uploadOpen: true,
      parsed: { ...parsedResult, valid: false, errors: ['缺少 SKILL.md'], warnings: ['检测到脚本'] },
    })
    expect(screen.getByText('Alpha')).toBeInTheDocument()
    expect(screen.getByText('技能描述')).toBeInTheDocument()
    expect(screen.getByText('资源 1 个')).toBeInTheDocument()
    expect(screen.getByText('scripts/run.py')).toBeInTheDocument()
    expect(screen.getByText('缺少 SKILL.md')).toBeInTheDocument()
    expect(screen.getByText('检测到脚本')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '确认保存' })).toBeDisabled()
  })

  it('解析中禁用确认并能转发保存与关闭', () => {
    const onUploadSave = vi.fn()
    const setUploadOpen = vi.fn()
    const { rerender } = render(
      <I18nProvider initialLocale="zh-CN">
        <SkillManagerDialogs {...createProps({ uploadOpen: true, uploadParsing: true, parsed: parsedResult })} />
      </I18nProvider>,
    )
    expect(screen.getByText('解析中…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '确认保存' })).toBeDisabled()

    rerender(
      <I18nProvider initialLocale="zh-CN">
        <SkillManagerDialogs
          {...createProps({ uploadOpen: true, parsed: parsedResult, onUploadSave, setUploadOpen })}
        />
      </I18nProvider>,
    )
    fireEvent.click(screen.getByRole('button', { name: '确认保存' }))
    expect(onUploadSave).toHaveBeenCalledTimes(1)

    fireEvent.click(screen.getByRole('button', { name: '取消' }))
    expect(setUploadOpen).toHaveBeenCalledWith(false)
  })
})

describe('SkillManagerDialogs 确认弹窗', () => {
  it('删除确认展示技能名并转发确认与关闭', () => {
    const onConfirmDelete = vi.fn()
    const setPendingDelete = vi.fn()
    renderDialogs({ pendingDelete: skill, onConfirmDelete, setPendingDelete })

    expect(screen.getByText(/确定删除技能 Alpha 吗？/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '确认删除' }))
    expect(onConfirmDelete).toHaveBeenCalledTimes(1)
    fireEvent.click(screen.getByRole('button', { name: '取消' }))
    expect(setPendingDelete).toHaveBeenCalledWith(null)
  })

  it('公开审核确认展示提示并转发确认，提交中禁用按钮', () => {
    const onConfirmReview = vi.fn()
    const { rerender } = render(
      <I18nProvider initialLocale="zh-CN">
        <SkillManagerDialogs {...createProps({ pendingReview: skill, onConfirmReview })} />
      </I18nProvider>,
    )
    expect(screen.getByText(/技能 Alpha 将转为公开技能并进入管理员审核。/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '提交审核' }))
    expect(onConfirmReview).toHaveBeenCalledTimes(1)

    rerender(
      <I18nProvider initialLocale="zh-CN">
        <SkillManagerDialogs {...createProps({ pendingReview: skill, reviewSubmitting: true })} />
      </I18nProvider>,
    )
    expect(screen.getByRole('button', { name: '处理中...' })).toBeDisabled()
  })
})
