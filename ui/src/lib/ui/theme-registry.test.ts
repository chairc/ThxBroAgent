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

import { beforeEach, describe, expect, it } from 'vitest'
import {
  DEFAULT_THEME_ID,
  THEME_ATTR,
  THEME_IDS,
  THEME_REGISTRY,
  THEME_STORAGE_KEY,
  applyThemeAttribute,
  isThemeId,
  normalizeThemeId,
} from './theme-registry'

describe('theme-registry', () => {
  beforeEach(() => {
    document.documentElement.removeAttribute(THEME_ATTR)
  })

  it('注册表与 id 列表一一对应，且只有默认风格标记为默认', () => {
    expect(THEME_REGISTRY.map((meta) => meta.id)).toEqual([...THEME_IDS])
    expect(THEME_REGISTRY.filter((meta) => meta.isDefault).map((meta) => meta.id)).toEqual([
      DEFAULT_THEME_ID,
    ])
    for (const meta of THEME_REGISTRY) {
      expect(meta.labelKey).toBe(`nav.theme.style.${meta.id}`)
    }
  })

  it('合法 id 原样返回', () => {
    for (const id of THEME_IDS) {
      expect(isThemeId(id)).toBe(true)
      expect(normalizeThemeId(id)).toBe(id)
    }
  })

  it('未知值一律回落默认风格', () => {
    for (const value of [null, undefined, '', 'neon', 0, 1, {}, [], true]) {
      expect(isThemeId(value)).toBe(false)
      expect(normalizeThemeId(value)).toBe(DEFAULT_THEME_ID)
    }
  })

  it('写入属性：非默认风格写 data-theme，默认风格移除属性', () => {
    applyThemeAttribute('azure')
    expect(document.documentElement.getAttribute(THEME_ATTR)).toBe('azure')

    applyThemeAttribute(DEFAULT_THEME_ID)
    expect(document.documentElement.hasAttribute(THEME_ATTR)).toBe(false)
  })

  it('存储键与属性名与动效偏好同构且互不冲突', () => {
    expect(THEME_STORAGE_KEY).toBe('ui-theme-preference')
    expect(THEME_ATTR).toBe('data-theme')
  })
})
