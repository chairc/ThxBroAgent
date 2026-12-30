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
import type { AdminRole } from '@/lib/api/types'
import {
  renderCategoryLabel,
  resolveRoleEditState,
  resolveRoleEditorHintKey,
} from './role-editor-panel'

function makeRole(overrides: Partial<AdminRole> = {}): AdminRole {
  return {
    role_id: 'role-1',
    org_id: null,
    key: 'custom-role',
    name: 'Custom Role',
    description: '',
    is_system: false,
    scope: 'platform',
    permission_codes: [],
    assignment_count: 0,
    ...overrides,
  }
}

describe('resolveRoleEditState', () => {
  it('无选中角色时返回平台作用域与只读状态', () => {
    expect(resolveRoleEditState(null, true, true)).toEqual({
      roleScope: 'platform',
      isSuperAdminRole: false,
      isBuiltinOrgRole: false,
      nameReadOnly: false,
      codesReadOnly: false,
    })
    expect(resolveRoleEditState(null, false, true)).toEqual({
      roleScope: 'platform',
      isSuperAdminRole: false,
      isBuiltinOrgRole: false,
      nameReadOnly: true,
      codesReadOnly: true,
    })
  })

  it('超管平台角色名称与权限码均只读', () => {
    const role = makeRole({ scope: 'platform', key: 'super_admin', is_system: true })
    expect(resolveRoleEditState(role, true, true)).toEqual({
      roleScope: 'platform',
      isSuperAdminRole: true,
      isBuiltinOrgRole: false,
      nameReadOnly: true,
      codesReadOnly: true,
    })
  })

  it('平台内置非超管角色仅受写权限控制名称只读', () => {
    const role = makeRole({ scope: 'platform', key: 'admin', is_system: true })
    expect(resolveRoleEditState(role, true, true)).toEqual({
      roleScope: 'platform',
      isSuperAdminRole: false,
      isBuiltinOrgRole: false,
      nameReadOnly: false,
      codesReadOnly: false,
    })
    expect(resolveRoleEditState(role, false, true).nameReadOnly).toBe(true)
  })

  it('组织内置角色名称只读但权限可配置', () => {
    const role = makeRole({ scope: 'organization', key: 'owner', is_system: true })
    expect(resolveRoleEditState(role, true, true)).toEqual({
      roleScope: 'organization',
      isSuperAdminRole: false,
      isBuiltinOrgRole: true,
      nameReadOnly: true,
      codesReadOnly: false,
    })
    expect(resolveRoleEditState(role, true, false).codesReadOnly).toBe(true)
  })

  it('组织自定义角色在可写且可读目录时可编辑', () => {
    const role = makeRole({ scope: 'organization', key: 'operator', is_system: false })
    expect(resolveRoleEditState(role, true, true)).toEqual({
      roleScope: 'organization',
      isSuperAdminRole: false,
      isBuiltinOrgRole: false,
      nameReadOnly: false,
      codesReadOnly: false,
    })
  })
})

describe('resolveRoleEditorHintKey', () => {
  const emptyState = { isSuperAdminRole: false, isBuiltinOrgRole: false }

  it('无写权限优先提示只读', () => {
    expect(resolveRoleEditorHintKey(
      { isSuperAdminRole: true, isBuiltinOrgRole: true },
      false,
    )).toBe('admin.identity.roles.readonlyHint')
  })

  it('超管角色提示拥有全部权限', () => {
    expect(resolveRoleEditorHintKey({ ...emptyState, isSuperAdminRole: true }, true))
      .toBe('admin.identity.roles.superAdminAllPermissions')
  })

  it('组织内置角色提示名称只读', () => {
    expect(resolveRoleEditorHintKey({ ...emptyState, isBuiltinOrgRole: true }, true))
      .toBe('admin.identity.roles.systemNameReadonlyHint')
  })

  it('普通可写角色无提示', () => {
    expect(resolveRoleEditorHintKey(emptyState, true)).toBeNull()
  })
})

describe('renderCategoryLabel', () => {
  it('已登记分类走文案键翻译，未知分类回退原标识', () => {
    const translate = (key: string) => `t:${key}`
    expect(renderCategoryLabel(translate, 'organization'))
      .toBe('t:admin.identity.permissions.category.organization')
    expect(renderCategoryLabel(translate, 'unknown-category')).toBe('unknown-category')
  })
})
