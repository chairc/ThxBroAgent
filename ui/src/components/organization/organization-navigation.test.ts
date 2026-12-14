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
