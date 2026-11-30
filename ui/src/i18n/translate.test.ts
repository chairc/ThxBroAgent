import { beforeEach, describe, expect, it, vi } from 'vitest'
import { interpolate, resetTranslationWarnings, translate } from './translate'

describe('translate', () => {
  beforeEach(() => {
    resetTranslationWarnings()
  })

  it('按语言返回字典文案', () => {
    expect(translate('en-US', 'nav.newTask')).toBe('New Task')
    expect(translate('zh-CN', 'nav.newTask')).toBe('新建任务')
  })

  it('插值替换占位符', () => {
    expect(translate('en-US', 'nav.unavailable', { label: 'Plugins' })).toBe('Plugins(coming soon)')
    expect(translate('zh-CN', 'nav.unavailable', { label: '插件' })).toBe('插件(暂未开放)')
  })

  it('缺失参数时保留占位符', () => {
    expect(interpolate('Hello {name}', {})).toBe('Hello {name}')
    expect(interpolate('Hello {name}', { name: 'Ada' })).toBe('Hello Ada')
  })

  it('缺键回退英文源并只告警一次', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const key = 'nav.__missing__' as never

    expect(translate('zh-CN', key)).toBe(key)
    expect(translate('zh-CN', key)).toBe(key)
    expect(warn).toHaveBeenCalledTimes(1)
    warn.mockRestore()
  })
})
