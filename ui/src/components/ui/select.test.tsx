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
import { fireEvent, render, screen } from '@testing-library/react'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from './select'
import { Sheet, SheetContent } from './sheet'

/** 渲染协议下拉框; container=sheet 时放入 Radix Dialog 抽屉内 */
function renderSelect(container: 'plain' | 'sheet') {
  const onChange = vi.fn()
  const body = (
    <Select value="openai" onValueChange={onChange}>
      <SelectTrigger>
        <span>openai</span>
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="openai">openai</SelectItem>
        <SelectItem value="anthropic">anthropic</SelectItem>
        <SelectItem value="gemini">gemini</SelectItem>
      </SelectContent>
    </Select>
  )
  render(
    container === 'sheet' ? (
      <Sheet open>
        <SheetContent>{body}</SheetContent>
      </Sheet>
    ) : (
      body
    ),
  )
  return onChange
}

describe('Select', () => {
  it('普通容器内可选择选项', () => {
    const onChange = renderSelect('plain')
    fireEvent.click(screen.getByRole('button'))
    fireEvent.click(screen.getByText('anthropic'))
    expect(onChange).toHaveBeenCalledWith('anthropic')
  })

  it('抽屉内可选择选项且不关闭抽屉', () => {
    const onChange = renderSelect('sheet')
    fireEvent.click(screen.getAllByRole('button')[0])

    const item = screen.getByText('anthropic')
    fireEvent.pointerDown(item)
    fireEvent.click(item)

    expect(onChange).toHaveBeenCalledWith('anthropic')
    expect(screen.queryByRole('dialog')).not.toBeNull()
  })

  it('抽屉内弹层显式恢复指针事件', () => {
    renderSelect('sheet')
    fireEvent.click(screen.getAllByRole('button')[0])

    // Radix Dialog 打开时 body 为 pointer-events:none, 弹层需显式覆盖才能点击
    const content = screen.getByText('anthropic').closest('[data-slot="select-content"]')
    expect(content).not.toBeNull()
    expect(content).toHaveStyle({ pointerEvents: 'auto' })
  })

  it('收起态展示当前取值对应的选项文案', () => {
    render(
      <Select value="anthropic" onValueChange={vi.fn()}>
        <SelectTrigger>
          <SelectValue placeholder="请选择" />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="openai">OpenAI</SelectItem>
          <SelectItem value="anthropic">Anthropic</SelectItem>
        </SelectContent>
      </Select>,
    )

    expect(screen.getByRole('button').textContent).toContain('Anthropic')
  })

  it('取值不在选项中时回退占位文案', () => {
    render(
      <Select value="unknown" onValueChange={vi.fn()}>
        <SelectTrigger>
          <SelectValue placeholder="请选择模型" />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="openai">OpenAI</SelectItem>
        </SelectContent>
      </Select>,
    )

    expect(screen.getByRole('button').textContent).toContain('请选择模型')
  })
})
