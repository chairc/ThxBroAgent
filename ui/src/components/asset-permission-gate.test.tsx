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
import { AssetPermissionGate, AssetReadonlyHint } from './asset-permission-gate'

const mocks = vi.hoisted(() => ({
  can: vi.fn<(code: string) => boolean>(() => true),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: mocks.can }),
}))

/** 渲染门控组件 */
function renderGate() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <AssetPermissionGate readCode="asset.task.read">
        <div>protected-content</div>
      </AssetPermissionGate>
    </I18nProvider>,
  )
}

describe('AssetPermissionGate', () => {
  beforeEach(() => {
    mocks.can.mockReset()
  })

  it('有读码时渲染子节点', () => {
    mocks.can.mockReturnValue(true)
    renderGate()

    expect(screen.getByText('protected-content')).toBeInTheDocument()
  })

  it('无读码时不挂载子节点并展示无权限提示', () => {
    mocks.can.mockReturnValue(false)
    renderGate()

    expect(screen.getByText('暂无访问该页面的权限。')).toBeInTheDocument()
    expect(screen.queryByText('protected-content')).toBeNull()
    expect(mocks.can).toHaveBeenCalledWith('asset.task.read')
  })

  it('只读提示渲染通用只读文案', () => {
    render(
      <I18nProvider initialLocale="zh-CN">
        <AssetReadonlyHint />
      </I18nProvider>,
    )

    expect(screen.getByText('只读模式：可查看内容，不可进行修改操作。')).toBeInTheDocument()
  })
})
