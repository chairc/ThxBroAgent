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

import { DataPagination } from './data-pagination'

describe('DataPagination', () => {
  it('总数为 0 时不渲染', () => {
    const { container } = render(
      <DataPagination page={1} pageSize={20} total={0} onPageChange={vi.fn()} />,
    )
    expect(container.querySelector('nav')).toBeNull()
  })

  it('点击上一页/下一页触发页码变化并夹取到有效范围', () => {
    const onPageChange = vi.fn()
    render(
      <DataPagination
        page={2}
        pageSize={10}
        total={35}
        onPageChange={onPageChange}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: '上一页' }))
    fireEvent.click(screen.getByRole('button', { name: '下一页' }))
    expect(onPageChange).toHaveBeenNthCalledWith(1, 1)
    expect(onPageChange).toHaveBeenNthCalledWith(2, 3)
  })

  it('页码跳转输入夹取到有效范围并支持回车提交', () => {
    const onPageChange = vi.fn()
    render(
      <DataPagination
        page={1}
        pageSize={10}
        total={35}
        onPageChange={onPageChange}
      />,
    )

    const input = screen.getByLabelText('跳转页码')
    fireEvent.change(input, { target: { value: '99' } })
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(onPageChange).toHaveBeenCalledWith(4)

    fireEvent.change(input, { target: { value: '0' } })
    fireEvent.click(screen.getByRole('button', { name: '跳转' }))
    // 已在第 1 页, 夹取后不重复触发
    expect(onPageChange).toHaveBeenCalledTimes(1)
  })

  it('每页条数切换触发回调', () => {
    const onPageSizeChange = vi.fn()
    render(
      <DataPagination
        page={1}
        pageSize={20}
        total={100}
        onPageChange={vi.fn()}
        onPageSizeChange={onPageSizeChange}
      />,
    )
    expect(screen.getByText('每页')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '20 条' }))
    fireEvent.click(screen.getByText('50 条'))
    expect(onPageSizeChange).toHaveBeenCalledWith(50)
  })

  it('输入未提交时页码变化会重置跳转输入框', () => {
    const onPageChange = vi.fn()
    const { rerender } = render(
      <DataPagination page={1} pageSize={10} total={35} onPageChange={onPageChange} />,
    )
    const input = screen.getByLabelText('跳转页码')
    fireEvent.change(input, { target: { value: '2' } })
    expect(input).toHaveValue('2')
    expect(onPageChange).not.toHaveBeenCalled()

    rerender(<DataPagination page={3} pageSize={10} total={35} onPageChange={onPageChange} />)
    expect(input).toHaveValue('3')
  })

  it('提交跳转后输入框保留夹取后的页码', () => {
    const onPageChange = vi.fn()
    render(
      <DataPagination page={1} pageSize={10} total={35} onPageChange={onPageChange} />,
    )
    const input = screen.getByLabelText('跳转页码')
    fireEvent.change(input, { target: { value: '99' } })
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(onPageChange).toHaveBeenCalledWith(4)
    expect(input).toHaveValue('4')
  })
})
