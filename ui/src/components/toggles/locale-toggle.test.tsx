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
import { LocaleToggle } from './locale-toggle'
import { I18nProvider } from '@/i18n/provider'

vi.mock('next/navigation', () => ({
  useRouter: () => ({ refresh: vi.fn() }),
}))

describe('LocaleToggle', () => {
  it('i18n 关闭时不渲染', () => {
    render(
      <I18nProvider i18nEnabled={false}>
        <LocaleToggle />
      </I18nProvider>,
    )

    expect(screen.queryByRole('button')).toBeNull()
  })

  it('i18n 开启时渲染可访问的语言切换按钮', () => {
    render(
      <I18nProvider initialLocale="en-US" i18nEnabled>
        <LocaleToggle />
      </I18nProvider>,
    )

    expect(screen.getByRole('button', { name: 'Switch language' })).toBeInTheDocument()
  })
})
