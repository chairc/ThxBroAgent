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
import {
  ADMIN_NAV_GROUPS,
  adminGroupOf,
  parseAdminView,
  resolveAdminView,
  visibleAdminGroups,
  type AdminViewKey,
} from './admin-navigation'

describe('parseAdminView', () => {
  it('无 ?tab= 时回退默认视图', () => {
    expect(parseAdminView(null)).toBe('users')
  })

  it('合法视图原样返回', () => {
    expect(parseAdminView('services')).toBe('services')
    expect(parseAdminView('drivequota')).toBe('drivequota')
  })

  it('旧别名映射到合并后的成员视图', () => {
    expect(parseAdminView('mcp')).toBe('services')
    expect(parseAdminView('a2a')).toBe('services')
    expect(parseAdminView('usage')).toBe('services')
    expect(parseAdminView('thirdparty')).toBe('config')
  })

  it('非法取值回退默认视图', () => {
    expect(parseAdminView('not-a-view')).toBe('users')
    expect(parseAdminView('')).toBe('users')
  })
})

describe('分组结构', () => {
  it('13 个成员视图各归属且仅归属一个大类', () => {
    const views = ADMIN_NAV_GROUPS.flatMap((group) => group.views.map((view) => view.value))
    const expected: AdminViewKey[] = [
      'users',
      'skills',
      'bots',
      'model',
      'services',
      'toolpacks',
      'content',
      'reviews',
      'assets',
      'orphans',
      'drivequota',
      'config',
      'releases',
    ]
    expect([...views].sort()).toEqual([...expected].sort())
    expect(new Set(views).size).toBe(views.length)
  })

  it('成员视图归属预期大类', () => {
    expect(adminGroupOf('model').key).toBe('capability')
    expect(adminGroupOf('services').key).toBe('capability')
    expect(adminGroupOf('toolpacks').key).toBe('capability')
    expect(adminGroupOf('content').key).toBe('content')
    expect(adminGroupOf('reviews').key).toBe('content')
    expect(adminGroupOf('orphans').key).toBe('assets')
    expect(adminGroupOf('config').key).toBe('platform')
    expect(adminGroupOf('releases').key).toBe('platform')
  })
})

const PLATFORM_PERMISSIONS = [
  'page.admin.users',
  'page.admin.skills',
  'page.admin.bots',
  'page.admin.model',
  'page.admin.services',
  'page.admin.toolpacks',
  'page.admin.content',
  'page.admin.reviews',
  'page.admin.config',
  'page.admin.releases',
]

/** 构造权限码判定函数 */
function canFrom(codes: readonly string[]): (code: string) => boolean {
  return (code) => codes.includes(code)
}

const allowAll = () => true

describe('visibleAdminGroups', () => {
  it('超管且资料库开启: 七个大类, 资产与配额含三个成员', () => {
    const groups = visibleAdminGroups({ libraryEnabled: true, can: allowAll })
    expect(groups.map((group) => group.key)).toEqual([
      'users',
      'skills',
      'bots',
      'capability',
      'content',
      'assets',
      'platform',
    ])
    expect(groups.find((group) => group.key === 'assets')?.views.map((view) => view.value)).toEqual([
      'assets',
      'orphans',
      'drivequota',
    ])
  })

  it('非超管: 按页面权限码过滤且不展示资产与配额大类', () => {
    const groups = visibleAdminGroups({
      libraryEnabled: true,
      can: canFrom(PLATFORM_PERMISSIONS),
    })
    expect(groups.map((group) => group.key)).not.toContain('assets')
    expect(groups).toHaveLength(6)
  })

  it('缺少页面权限码的视图不展示', () => {
    const groups = visibleAdminGroups({
      libraryEnabled: true,
      can: canFrom(['page.admin.users']),
    })
    expect(groups).toHaveLength(1)
    expect(groups[0].views.map((view) => view.value)).toEqual(['users'])
  })

  it('仅组织管理员时只保留用户大类', () => {
    const groups = visibleAdminGroups({
      isOrgManager: true,
      libraryEnabled: true,
      can: () => false,
    })
    expect(groups.map((group) => group.key)).toEqual(['users'])
  })

  it('资料库关闭: 仅隐藏配额成员, 资产与配额大类保留其余成员', () => {
    const groups = visibleAdminGroups({ libraryEnabled: false, can: allowAll })
    const assets = groups.find((group) => group.key === 'assets')
    expect(assets?.views.map((view) => view.value)).toEqual(['assets', 'orphans'])
  })
})

describe('resolveAdminView', () => {
  it('可见视图原样返回', () => {
    const groups = visibleAdminGroups({ libraryEnabled: true, can: allowAll })
    expect(resolveAdminView('orphans', groups)).toBe('orphans')
  })

  it('非超管访问超管视图回退首个可见成员', () => {
    const groups = visibleAdminGroups({
      libraryEnabled: true,
      can: canFrom(PLATFORM_PERMISSIONS),
    })
    expect(resolveAdminView('assets', groups)).toBe('users')
    expect(resolveAdminView('orphans', groups)).toBe('users')
  })

  it('资料库关闭时配额视图回退首个可见成员', () => {
    const groups = visibleAdminGroups({ libraryEnabled: false, can: allowAll })
    expect(resolveAdminView('drivequota', groups)).toBe('users')
  })
})
