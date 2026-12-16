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
import { act, fireEvent, render, screen } from '@testing-library/react'
import { I18nProvider, useI18n } from './provider'
import { LOCALE_COOKIE } from './config'

const routerRefresh = vi.fn()

vi.mock('next/navigation', () => ({
  useRouter: () => ({ refresh: routerRefresh }),
}))

function Consumer() {
  const { locale, enabled, t, setLocale } = useI18n()
  return (
    <div>
      <span data-testid="locale">{locale}</span>
      <span data-testid="enabled">{String(enabled)}</span>
      <span data-testid="text">{t('nav.newTask')}</span>
      <button type="button" onClick={() => setLocale('zh-CN')}>
        切换中文
      </button>
      <button type="button" onClick={() => setLocale('en-US')}>
        切换英文
      </button>
    </div>
  )
}

describe('I18nProvider', () => {
  beforeEach(() => {
    routerRefresh.mockReset()
    document.cookie = `${LOCALE_COOKIE}=; path=/; max-age=0`
    document.documentElement.lang = 'zh-CN'
  })

  it('开启且首屏 en-US 时按英文渲染', () => {
    render(
      <I18nProvider initialLocale="en-US" i18nEnabled>
        <Consumer />
      </I18nProvider>,
    )

    expect(screen.getByTestId('locale').textContent).toBe('en-US')
    expect(screen.getByTestId('enabled').textContent).toBe('true')
    expect(screen.getByTestId('text').textContent).toBe('New Task')
  })

  it('关闭时强制 legacy 中文且切换无效', () => {
    render(
      <I18nProvider initialLocale="en-US" i18nEnabled={false}>
        <Consumer />
      </I18nProvider>,
    )

    expect(screen.getByTestId('locale').textContent).toBe('zh-CN')
    expect(screen.getByTestId('enabled').textContent).toBe('false')
    expect(screen.getByTestId('text').textContent).toBe('新建任务')

    act(() => {
      fireEvent.click(screen.getByText('切换英文'))
    })
    expect(screen.getByTestId('locale').textContent).toBe('zh-CN')
    expect(document.cookie).not.toContain(`${LOCALE_COOKIE}=en-US`)
  })

  it('切换语言写 Cookie、更新 html lang 并刷新路由', () => {
    render(
      <I18nProvider initialLocale="en-US" i18nEnabled>
        <Consumer />
      </I18nProvider>,
    )

    act(() => {
      fireEvent.click(screen.getByText('切换中文'))
    })

    expect(document.cookie).toContain(`${LOCALE_COOKIE}=zh-CN`)
    expect(document.documentElement.lang).toBe('zh-CN')
    expect(screen.getByTestId('text').textContent).toBe('新建任务')
    expect(routerRefresh).toHaveBeenCalledTimes(1)
  })
})
