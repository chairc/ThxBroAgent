import { describe, expect, it } from 'vitest'

import {
  DEFAULT_USER_CENTER_SECTION,
  parseUserCenterSection,
  resolveUserCenterSection,
  visibleUserCenterSections,
} from './user-center-nav'

describe('user-center-nav', () => {
  it('解析合法分区并回退非法取值', () => {
    expect(parseUserCenterSection('roles')).toBe('roles')
    expect(parseUserCenterSection(null)).toBe(DEFAULT_USER_CENTER_SECTION)
    expect(parseUserCenterSection('unknown')).toBe(DEFAULT_USER_CENTER_SECTION)
  })

  it('旧分区取值映射到用户分区', () => {
    expect(parseUserCenterSection('members')).toBe('users')
    expect(parseUserCenterSection('overview')).toBe('users')
  })

  it('平台模式始终展示四个必备分区', () => {
    const visible = visibleUserCenterSections({ subscriptionPlan: false })
    expect(visible.map((item) => item.value)).toEqual([
      'users',
      'roles',
      'permissions',
      'organizations',
    ])
  })

  it('组织模式隐藏计划分区', () => {
    const visible = visibleUserCenterSections({ orgMode: true, subscriptionPlan: true })
    expect(visible.map((item) => item.value)).toEqual([
      'users',
      'roles',
      'permissions',
      'organizations',
    ])
  })

  it('计划开关独立控制计划分区', () => {
    const visible = visibleUserCenterSections({ subscriptionPlan: true })
    expect(visible.map((item) => item.value)).toEqual([
      'users',
      'roles',
      'permissions',
      'organizations',
      'plans',
    ])
  })

  it('不可见分区收敛到首个可见分区', () => {
    const visible = visibleUserCenterSections({ subscriptionPlan: false })
    expect(resolveUserCenterSection('plans', visible)).toBe('users')
  })
})
