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
