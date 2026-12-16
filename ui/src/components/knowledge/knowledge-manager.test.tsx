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
import { KnowledgeManager } from './knowledge-manager'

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
})
