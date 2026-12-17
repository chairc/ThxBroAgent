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
import { render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import type { DriveUsageData } from '@/lib/api/types'
import { DriveQuotaBar } from './drive-quota-bar'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

/** 渲染用量条并返回容器 */
function renderBar(usage: DriveUsageData | null) {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <DriveQuotaBar usage={usage} />
    </I18nProvider>
  )
}

describe('DriveQuotaBar', () => {
  it('用量未加载时只展示占位条', () => {
    const { container } = renderBar(null)
    expect(screen.queryByText(/已用/)).toBeNull()
    expect(container.querySelector('.h-2')).not.toBeNull()
  })

  it('配额为 0 表示不限且不计算百分比', () => {
    const { container } = renderBar({ used_bytes: 2048, quota_bytes: 0, file_count: 3 })
    expect(screen.getByText('已用 2.00 KB / 不限')).toBeInTheDocument()
    expect(screen.getByText('3 个文件')).toBeInTheDocument()
    expect(container.querySelector('div[style*="width"]')).toHaveStyle({ width: '0%' })
  })

  it('接近配额时进度条转为警示色', () => {
    const { container } = renderBar({ used_bytes: 950, quota_bytes: 1000, file_count: 1 })
    const bar = container.querySelector('div[style*="width"]')
    expect(bar).toHaveStyle({ width: '95%' })
    expect(bar?.className).toContain('bg-warning-500')
  })

  it('超出配额时给出提示并使用危险色', () => {
    const { container } = renderBar({ used_bytes: 2000, quota_bytes: 1000, file_count: 2 })
    expect(screen.getByText('云空间配额不足，请删除文件或联系管理员扩容。')).toBeInTheDocument()
    const bar = container.querySelector('div[style*="width"]')
    expect(bar).toHaveStyle({ width: '100%' })
    expect(bar?.className).toContain('bg-destructive')
  })
})
