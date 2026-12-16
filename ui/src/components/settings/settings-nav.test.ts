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
import { messages } from '@/i18n/messages/en-US'
import type { MessageKey } from '@/i18n/types'
import { DEFAULT_SETTINGS_SECTION, SETTINGS_NAV_GROUPS, filterSettingsNav } from './settings-nav'

/** 测试用文案取值: 直接查英文源字典 */
const translate = (key: MessageKey) => messages[key]

describe('settings-nav', () => {
  it('默认打开「功能」面板', () => {
    expect(DEFAULT_SETTINGS_SECTION).toBe('general')
  })

  it('配置为四组十三项, 其中三项未实现', () => {
    expect(SETTINGS_NAV_GROUPS.map((group) => group.key)).toEqual([
      'general',
      'features',
      'security',
      'about',
    ])

    const items = SETTINGS_NAV_GROUPS.flatMap((group) => group.items)
    expect(items).toHaveLength(13)
    expect(items.filter((item) => item.comingSoon).map((item) => item.id)).toEqual([
      'plan',
      'dataManagement',
      'securityCenter',
    ])
  })

  it('个性化已开放, 不再是未实现条目且可被搜索命中', () => {
    const item = SETTINGS_NAV_GROUPS.flatMap((group) => group.items).find(
      (entry) => entry.id === 'personalization',
    )

    expect(item?.comingSoon).toBeFalsy()
    const groups = filterSettingsNav('personalization', translate)
    expect(groups.map((group) => group.items.map((entry) => entry.id))).toEqual([
      ['personalization'],
    ])
  })

  it('自定义模型已开放, 不再是未实现条目', () => {
    const item = SETTINGS_NAV_GROUPS.flatMap((group) => group.items).find(
      (entry) => entry.id === 'customModel',
    )

    expect(item?.comingSoon).toBeFalsy()
  })

  it('空查询返回全部分组, 且不改动原配置', () => {
    const groups = filterSettingsNav('   ', translate)

    expect(groups.map((group) => group.items.length)).toEqual([6, 4, 2, 1])
    expect(groups[0].items).not.toBe(SETTINGS_NAV_GROUPS[0].items)
  })

  it('按条目文案过滤, 大小写不敏感', () => {
    const groups = filterSettingsNav('KEYBOARD', translate)

    expect(groups).toHaveLength(1)
    expect(groups[0].items.map((item) => item.id)).toEqual(['shortcuts'])
  })

  it('新增的对话条目可被搜索命中', () => {
    const groups = filterSettingsNav('chat', translate)

    expect(groups).toHaveLength(1)
    expect(groups[0].items.map((item) => item.id)).toEqual(['chatFlow'])
  })

  it('命中分组标题时保留该组全部条目', () => {
    const groups = filterSettingsNav('Data & Security', translate)

    expect(groups).toHaveLength(1)
    expect(groups[0].items.map((item) => item.id)).toEqual(['dataManagement', 'securityCenter'])
  })

  it('无命中时返回空列表', () => {
    expect(filterSettingsNav('not-a-setting', translate)).toEqual([])
  })
})
