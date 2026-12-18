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
import { I18nProvider } from '@/i18n/provider'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))
import {
  StorageSizeInput,
  bytesToUnitText,
  detectStorageUnit,
} from './storage-size-input'

describe('StorageSizeInput', () => {
  it('字节与单位双向换算（2147483648 ↔ 2 GB）', () => {
    expect(bytesToUnitText(2147483648, 'GB')).toBe('2')
    expect(detectStorageUnit(2147483648)).toBe('GB')
    expect(detectStorageUnit(500)).toBe('B')
    expect(bytesToUnitText(1099511627776, 'TB')).toBe('1')
    expect(detectStorageUnit(1099511627776)).toBe('TB')
  })

  it('支持两位小数展示', () => {
    expect(bytesToUnitText(1536, 'KB')).toBe('1.5')
  })

  it('输入数字后按字节回调，非法负值不回调', () => {
    const onChange = vi.fn()
    render(
      <I18nProvider initialLocale="zh-CN">
        <StorageSizeInput value={2147483648} onChange={onChange} ariaLabel="容量" />
      </I18nProvider>,
    )
    const input = screen.getByLabelText('容量')
    expect(input).toHaveValue(2)
    fireEvent.change(input, { target: { value: '3' } })
    expect(onChange).toHaveBeenLastCalledWith(3221225472)
    onChange.mockClear()
    fireEvent.change(input, { target: { value: '-1' } })
    expect(onChange).not.toHaveBeenCalled()
  })
})
