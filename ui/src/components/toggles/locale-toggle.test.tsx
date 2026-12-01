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
