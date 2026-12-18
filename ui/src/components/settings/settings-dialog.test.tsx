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

import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { SettingsDialog } from './settings-dialog'
import { I18nProvider } from '@/i18n/provider'
import { MotionProvider } from '@/providers/motion-provider'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

/** 渲染设置窗口(i18n 默认关闭 → legacy 中文) */
function renderDialog({ i18nEnabled = false }: { i18nEnabled?: boolean } = {}) {
  return render(
    <I18nProvider initialLocale="en-US" i18nEnabled={i18nEnabled}>
      <MotionProvider>
        <SettingsDialog open onOpenChange={() => {}} />
      </MotionProvider>
    </I18nProvider>,
  )
}

describe('SettingsDialog', () => {
  it('渲染四组导航标题与全部条目', () => {
    renderDialog()
    const nav = screen.getByRole('navigation')

    expect(within(nav).getByText('设置')).toBeInTheDocument()
    expect(within(nav).getByText('数据与安全')).toBeInTheDocument()
    expect(within(nav).getByText('关于和获取帮助')).toBeInTheDocument()
    expect(within(nav).getByText('个人主页')).toBeInTheDocument()
  })

  it('搜索框过滤左栏条目', () => {
    renderDialog()
    const nav = screen.getByRole('navigation')

    fireEvent.change(screen.getByRole('searchbox'), { target: { value: '快捷键' } })

    expect(within(nav).getByText('快捷键')).toBeInTheDocument()
    expect(within(nav).queryByText('个人主页')).toBeNull()
    expect(within(nav).queryByText('我的记忆')).toBeNull()
  })

  it('未实现条目置灰不可点击', () => {
    renderDialog()
    const nav = screen.getByRole('navigation')

    const dataManagement = within(nav).getByRole('button', { name: /数据管理/ })
    expect(dataManagement).toBeDisabled()
    expect(within(dataManagement).getByText('即将上线')).toBeInTheDocument()
  })

  it('点击条目后右栏切换为对应面板', () => {
    renderDialog()

    fireEvent.click(screen.getByRole('button', { name: '快捷键' }))

    expect(screen.getByRole('heading', { name: '快捷键' })).toBeInTheDocument()
    expect(screen.getByText('Alt+N')).toBeInTheDocument()
  })

  it('i18n 关闭时「功能」面板不展示语言行', () => {
    renderDialog()

    expect(screen.getByRole('heading', { name: '功能' })).toBeInTheDocument()
    expect(screen.queryByText('界面语言')).toBeNull()
  })

  it('i18n 开启时「功能」面板展示语言选择', () => {
    renderDialog({ i18nEnabled: true })

    expect(screen.getByText('Interface language')).toBeInTheDocument()
  })

  it('点击键位可录制新绑定, 垃圾桶可清除绑定', () => {
    renderDialog()
    fireEvent.click(screen.getByRole('button', { name: '快捷键' }))

    const row = screen.getByText('新建任务').closest('li') as HTMLElement
    const recordButton = within(row).getByRole('button', { name: '点击设置快捷键' })

    fireEvent.click(recordButton)
    expect(within(row).getByText('按下组合键，Esc 取消')).toBeInTheDocument()

    fireEvent.keyDown(window, { code: 'KeyO', key: 'o', altKey: true })
    expect(within(row).getByText('Alt+O')).toBeInTheDocument()

    fireEvent.click(within(row).getByRole('button', { name: '清除绑定' }))
    expect(within(row).getByText('未绑定')).toBeInTheDocument()
    expect(within(row).getByRole('button', { name: '清除绑定' })).toBeDisabled()

    fireEvent.click(screen.getByRole('button', { name: '恢复默认键位' }))
    expect(within(row).getByText('Alt+N')).toBeInTheDocument()
  })

})
