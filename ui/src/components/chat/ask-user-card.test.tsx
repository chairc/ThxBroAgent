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
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { AskUserCard } from './ask-user-card'
import { I18nProvider } from '@/i18n/provider'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

function renderCard(props: React.ComponentProps<typeof AskUserCard>) {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <AskUserCard {...props} />
    </I18nProvider>,
  )
}

describe('AskUserCard 反问选择列表', () => {
  it('渲染问题、候选答案并一键提交', async () => {
    const onAnswer = vi.fn()
    renderCard({
      question: '您希望使用哪种格式？',
      options: ['PDF', 'Word'],
      onAnswer,
    })

    expect(screen.getByText('需要你确认')).toBeInTheDocument()
    expect(screen.getByText('您希望使用哪种格式？')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'PDF' }))

    await waitFor(() => expect(onAnswer).toHaveBeenCalledWith('PDF'))
    expect(screen.getByText('已作答')).toBeInTheDocument()
  })

  it('支持输入自定义回答并发送', async () => {
    const onAnswer = vi.fn()
    renderCard({ question: '请补充说明', options: ['A'], onAnswer })

    fireEvent.click(screen.getByRole('button', { name: '自定义回答' }))
    const input = screen.getByRole('textbox', { name: '自定义回答' })
    fireEvent.change(input, { target: { value: '  使用表格展示  ' } })

    fireEvent.click(screen.getByRole('button', { name: '发送' }))

    await waitFor(() => expect(onAnswer).toHaveBeenCalledWith('使用表格展示'))
  })

  it('无回答回调时选项禁用且不展示自定义入口', () => {
    renderCard({ question: '您希望使用哪种格式？', options: ['PDF'] })

    expect(screen.getByRole('button', { name: 'PDF' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: '自定义回答' })).toBeNull()
  })

  it('未提供候选答案时只展示问题', () => {
    renderCard({ question: '请补充说明', options: [], onAnswer: vi.fn() })

    expect(screen.queryByText('选择一个回答')).toBeNull()
    expect(screen.getByText('请补充说明')).toBeInTheDocument()
  })
})
