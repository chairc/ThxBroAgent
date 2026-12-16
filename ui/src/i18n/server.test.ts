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
