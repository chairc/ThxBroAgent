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
import { fireEvent, render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { DEFAULT_UI_FEATURES, type UiFeatures } from '@/lib/api/features'
import { LibraryShell } from './library-shell'

const mocks = vi.hoisted(() => ({
  features: { current: {} as UiFeatures },
  can: vi.fn<(code: string) => boolean>(() => true),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: mocks.can }),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/hooks/use-ui-features', () => ({
  useUiFeatures: () => mocks.features.current,
}))

vi.mock('@/components/ui/sidebar', () => ({
  SidebarTrigger: () => null,
  HEADER_SIDEBAR_TRIGGER_CLASS: '',
}))

vi.mock('@/components/knowledge/knowledge-manager', () => ({
  KnowledgeManager: () => <div>knowledge-mock</div>,
}))

vi.mock('./drive-manager', () => ({
  DriveManager: ({ shareLinkEnabled }: { shareLinkEnabled: boolean }) => (
    <div>drive-mock-{String(shareLinkEnabled)}</div>
  ),
}))

/** 渲染资料库外壳 */
function renderShell() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <LibraryShell />
    </I18nProvider>
  )
}

describe('LibraryShell', () => {
  beforeEach(() => {
    mocks.features.current = { ...DEFAULT_UI_FEATURES, library: false }
    mocks.can.mockReset()
    mocks.can.mockReturnValue(true)
  })

  it('开关关闭时退化为原知识库页面', () => {
    renderShell()

    expect(screen.getByText('knowledge-mock')).toBeInTheDocument()
    expect(screen.queryByRole('tablist')).toBeNull()
    expect(screen.queryByText('资料库')).toBeNull()
  })

  it('开关开启时展示双标签并默认停留在知识库', () => {
    mocks.features.current = { ...DEFAULT_UI_FEATURES, library: true }
    renderShell()

    expect(screen.getByText('资料库')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: '知识库' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByText('knowledge-mock')).toBeInTheDocument()
  })

  it('切换到文件库时按开关传入外链能力', () => {
    mocks.features.current = {
      ...DEFAULT_UI_FEATURES,
      library: true,
      library_share_link: true,
    }
    renderShell()

    fireEvent.click(screen.getByRole('tab', { name: '文件库' }))

    expect(screen.getByText('drive-mock-true')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: '文件库' })).toHaveAttribute('aria-selected', 'true')
  })

  it('无知识库与文件库读码时不挂载面板并提示无权限', () => {
    mocks.features.current = { ...DEFAULT_UI_FEATURES, library: true }
    mocks.can.mockReturnValue(false)
    renderShell()

    expect(screen.getByText('暂无访问该页面的权限。')).toBeInTheDocument()
    expect(screen.queryByText('knowledge-mock')).toBeNull()
    expect(screen.queryByText(/drive-mock/)).toBeNull()
  })

  it('仅有文件库读码时只展示文件库标签与面板', () => {
    mocks.features.current = { ...DEFAULT_UI_FEATURES, library: true }
    mocks.can.mockImplementation(
      (code: string) => code === 'asset.library.drive.read'
    )
    renderShell()

    expect(screen.queryByRole('tab', { name: '知识库' })).toBeNull()
    expect(screen.getByRole('tab', { name: '文件库' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.queryByText('knowledge-mock')).toBeNull()
    expect(screen.getByText('drive-mock-false')).toBeInTheDocument()
  })

  it('资料库开关关闭且无知识库读码时不渲染知识库面板', () => {
    mocks.features.current = { ...DEFAULT_UI_FEATURES, library: false }
    mocks.can.mockReturnValue(false)
    renderShell()

    expect(screen.getByText('暂无访问该页面的权限。')).toBeInTheDocument()
    expect(screen.queryByText('knowledge-mock')).toBeNull()
  })
})
