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
  DEFAULT_ORGANIZATION_VIEW,
  ORGANIZATION_VIEWS,
  ORGANIZATION_VIEW_PERMISSION_CODES,
  parseOrganizationView,
  resolveOrganizationView,
  visibleOrganizationViews,
} from './organization-navigation'

describe('parseOrganizationView', () => {
  it('无参数回退概览', () => {
    expect(parseOrganizationView(null)).toBe(DEFAULT_ORGANIZATION_VIEW)
  })

  it('合法分区原样返回', () => {
    expect(parseOrganizationView('members')).toBe('members')
    expect(parseOrganizationView('permissions')).toBe('permissions')
  })

  it('非法值回退概览', () => {
    expect(parseOrganizationView('users')).toBe('overview')
    expect(parseOrganizationView('')).toBe('overview')
  })
})

describe('visibleOrganizationViews', () => {
  it('只展示已授予页面码的分区', () => {
    const views = visibleOrganizationViews(
      (code) => code !== ORGANIZATION_VIEW_PERMISSION_CODES.roles,
    )
    expect(views.map((item) => item.value)).toEqual([
      'overview',
      'members',
      'permissions',
      'audit',
    ])
  })

  it('全部分区都有页面码映射', () => {
    expect(Object.keys(ORGANIZATION_VIEW_PERMISSION_CODES).sort()).toEqual(
      ORGANIZATION_VIEWS.map((item) => item.value).sort(),
    )
    expect(
      Object.values(ORGANIZATION_VIEW_PERMISSION_CODES).every(
        (code) => code.startsWith('page.organization.'),
      ),
    ).toBe(true)
  })
})

describe('resolveOrganizationView', () => {
  it('不可见分区回退首个可见分区', () => {
    const views = visibleOrganizationViews(
      (code) => code === ORGANIZATION_VIEW_PERMISSION_CODES.members,
    )
    expect(resolveOrganizationView('roles', views)).toBe('members')
  })
})
