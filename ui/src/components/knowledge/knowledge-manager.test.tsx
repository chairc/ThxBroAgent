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
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nProvider, useI18n } from '@/i18n/provider'
import type { KnowledgeBase } from '@/lib/api/types'
import { KnowledgeManager } from './knowledge-manager'

/** 测试用知识库 */
const TEST_KB: KnowledgeBase = {
  kb_id: 'kb-1',
  name: '产品知识库',
  description: '产品文档与常见问题',
  icon: '',
  scope: 'global',
  enabled: true,
  chunk_mode: 'general',
  parent_child_mode: 'paragraph',
  chunk_delimiter: '\\n',
  preprocessing_rules: [],
  index_method: 'high_quality',
  retrieval_mode: 'hybrid',
  embedding_base_url: '',
  embedding_model: '',
  embedding_dim: 768,
  similarity_threshold: 0.5,
  top_k: 3,
  rerank_model: '',
  chunk_size: 1024,
  chunk_overlap: 50,
  created_at: null,
  updated_at: null,
}

const mocks = vi.hoisted(() => ({
  can: vi.fn<(code: string) => boolean>(() => true),
  listKnowledgeBases: vi.fn(),
  listDocuments: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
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

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}))

vi.mock('@/lib/api/knowledge', () => ({
  knowledgeApi: {
    listKnowledgeBases: mocks.listKnowledgeBases,
    listDocuments: mocks.listDocuments,
    updateKnowledgeBase: vi.fn(),
    deleteKnowledgeBase: vi.fn(),
    importDocument: vi.fn(),
    deleteDocument: vi.fn(),
  },
}))

vi.mock('./knowledge-create-wizard', () => ({
  KnowledgeCreateWizard: () => <div>create-wizard</div>,
}))
vi.mock('./knowledge-form-dialog', () => ({
  KnowledgeSettingsForm: () => <div>settings-form</div>,
}))
vi.mock('./document-import-dialog', () => ({
  DocumentImportPanel: () => <div>import-panel</div>,
}))
vi.mock('./document-detail-view', () => ({
  DocumentDetailView: () => <div>document-detail</div>,
}))

/** 渲染知识库管理面板 */
function renderManager() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <KnowledgeManager />
    </I18nProvider>,
  )
}

/** 测试用语言切换按钮 */
function LocaleSwitch() {
  const { setLocale } = useI18n()
  return (
    <button type="button" onClick={() => setLocale('en-US')}>switch-locale</button>
  )
}

describe('KnowledgeManager 权限门控', () => {
  beforeEach(() => {
    mocks.can.mockReset()
    mocks.listKnowledgeBases.mockReset()
    mocks.listDocuments.mockReset()
    mocks.listKnowledgeBases.mockResolvedValue({ knowledge_bases: [] })
    mocks.listDocuments.mockResolvedValue({ documents: [] })
  })

  it('无知识库读码时不请求并提示无权限', () => {
    mocks.can.mockReturnValue(false)
    renderManager()

    expect(screen.getByText('暂无访问该页面的权限。')).toBeInTheDocument()
    expect(mocks.listKnowledgeBases).not.toHaveBeenCalled()
  })

  it('仅有读码时只读展示并隐藏新建入口', async () => {
    mocks.can.mockImplementation((code: string) => code === 'asset.library.knowledge.read')
    renderManager()

    await waitFor(() => expect(mocks.listKnowledgeBases).toHaveBeenCalledTimes(1))
    expect(screen.getByText('只读模式：可查看内容，不可进行修改操作。')).toBeInTheDocument()
    expect(screen.queryByTitle('新建知识库')).toBeNull()
    expect(screen.queryByRole('button', { name: '新建知识库' })).toBeNull()
  })

  it('读写码齐备时展示新建入口', async () => {
    mocks.can.mockReturnValue(true)
    renderManager()

    await waitFor(() => expect(mocks.listKnowledgeBases).toHaveBeenCalledTimes(1))
    expect(screen.getAllByTitle('新建知识库').length).toBeGreaterThan(0)
    expect(screen.getAllByRole('button', { name: '新建知识库' }).length).toBeGreaterThan(0)
  })

  it('切换语言后使用最新翻译函数重新加载知识库列表', async () => {
    mocks.can.mockReturnValue(true)
    render(
      <I18nProvider initialLocale="zh-CN" i18nEnabled>
        <LocaleSwitch />
        <KnowledgeManager />
      </I18nProvider>,
    )

    await waitFor(() => expect(mocks.listKnowledgeBases).toHaveBeenCalledTimes(1))
    fireEvent.click(screen.getByRole('button', { name: 'switch-locale' }))
    await waitFor(() => expect(mocks.listKnowledgeBases).toHaveBeenCalledTimes(2))
  })

  it('加载知识库后展示总览卡片并进入详情管理', async () => {
    mocks.can.mockReturnValue(true)
    mocks.listKnowledgeBases.mockResolvedValue({ knowledge_bases: [TEST_KB] })
    renderManager()

    const card = await screen.findByTitle('进入「产品知识库」管理')
    expect(screen.getByText('共 1 个知识库, 点击卡片进入配置与管理')).toBeInTheDocument()
    fireEvent.click(card)

    expect(screen.getByText('配置概览')).toBeInTheDocument()
    expect(screen.getByText('文档管理')).toBeInTheDocument()
    expect(await screen.findByText('暂无文档, 点击「导入文档」添加')).toBeInTheDocument()
    expect(mocks.listDocuments).toHaveBeenCalledWith('kb-1')
  })

  it('只读模式下详情页隐藏写操作入口', async () => {
    mocks.can.mockImplementation((code: string) => code === 'asset.library.knowledge.read')
    mocks.listKnowledgeBases.mockResolvedValue({ knowledge_bases: [TEST_KB] })
    renderManager()

    fireEvent.click(await screen.findByTitle('进入「产品知识库」管理'))
    expect(await screen.findByText('暂无文档, 点击「导入文档」添加')).toBeInTheDocument()
    expect(screen.getByText('配置概览')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '编辑设置' })).toBeNull()
    expect(screen.queryByTitle('导入文档')).toBeNull()
  })

  it('详情页删除按钮打开知识库删除确认框', async () => {
    mocks.can.mockReturnValue(true)
    mocks.listKnowledgeBases.mockResolvedValue({ knowledge_bases: [TEST_KB] })
    renderManager()

    fireEvent.click(await screen.findByTitle('进入「产品知识库」管理'))
    expect(await screen.findByText('暂无文档, 点击「导入文档」添加')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '删除' }))
    expect(await screen.findByText('确认删除知识库')).toBeInTheDocument()
  })
})
