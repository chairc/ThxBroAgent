import { describe, expect, it } from 'vitest'
import { resolveServerLocale } from './server'

describe('resolveServerLocale', () => {
  it('开关关闭时忽略 Cookie 与默认语言, 固定 legacy 中文', () => {
    expect(resolveServerLocale('en-US', { i18n_enabled: false, default_locale: 'en-US' })).toBe('zh-CN')
    expect(resolveServerLocale('en-US', null)).toBe('zh-CN')
  })

  it('开关开启时 Cookie 优先', () => {
    expect(resolveServerLocale('zh-CN', { i18n_enabled: true, default_locale: 'en-US' })).toBe('zh-CN')
  })

  it('无 Cookie 时使用管理端默认语言', () => {
    expect(resolveServerLocale(null, { i18n_enabled: true, default_locale: 'zh-CN' })).toBe('zh-CN')
    expect(resolveServerLocale(undefined, { i18n_enabled: true, default_locale: 'zh-CN' })).toBe('zh-CN')
  })

  it('缺省时回退出厂 en-US', () => {
    expect(resolveServerLocale(null, { i18n_enabled: true })).toBe('en-US')
    expect(resolveServerLocale('fr-FR', { i18n_enabled: true })).toBe('en-US')
  })
})
