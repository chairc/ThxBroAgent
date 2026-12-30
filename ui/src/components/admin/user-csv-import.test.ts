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
import { parseUserCsvRow, type UserCsvImportTranslate } from './user-csv-import'

const labels: Record<string, string> = {
  'admin.identity.users.csvUsername': '用户名',
  'admin.identity.users.csvPassword': '密码',
  'admin.identity.users.csvEmail': '邮箱',
  'admin.identity.users.csvPhone': '手机号',
  'admin.identity.users.csvRole': '角色',
  'admin.users.role.admin': '管理员',
  'admin.users.role.user': '普通用户',
}

const t: UserCsvImportTranslate = (key, params) => {
  const label = labels[key] ?? key
  if (!params) return label
  return `${label}:${JSON.stringify(params)}`
}

describe('parseUserCsvRow', () => {
  it('优先按本地化表头解析并创建用户', () => {
    const seen = new Set<string>()
    const result = parseUserCsvRow(
      { 用户名: 'alice', 密码: 'password1', 邮箱: 'a@example.com', 手机号: '13800000000', 角色: '管理员' },
      t,
      seen,
    )
    expect(result).toEqual({
      ok: true,
      value: {
        username: 'alice',
        password: 'password1',
        email: 'a@example.com',
        phone: '13800000000',
        role: 'admin',
      },
    })
    expect(seen.has('alice')).toBe(true)
  })

  it('表头缺失时回退英文键且角色默认 user', () => {
    const result = parseUserCsvRow(
      { username: 'bob', password: 'password1', phone: '13800000001' },
      t,
      new Set(),
    )
    expect(result).toEqual({
      ok: true,
      value: {
        username: 'bob',
        password: 'password1',
        phone: '13800000001',
        email: '',
        role: 'user',
      },
    })
  })

  it('用户名缺失、重复、密码过短、缺少联系方式与非法角色分别给出原因', () => {
    expect(parseUserCsvRow({ 密码: 'password1', 手机号: '1' }, t, new Set())).toEqual({
      ok: false,
      reason: 'admin.identity.org.importMissing:{"field":"用户名"}',
    })
    expect(
      parseUserCsvRow(
        { 用户名: 'alice', 密码: 'password1', 手机号: '1' },
        t,
        new Set(['alice']),
      ),
    ).toEqual({ ok: false, reason: 'admin.identity.users.importDuplicateUsername' })
    expect(
      parseUserCsvRow({ 用户名: 'alice', 密码: 'short', 手机号: '1' }, t, new Set()),
    ).toEqual({ ok: false, reason: 'admin.identity.users.importPasswordTooShort' })
    expect(
      parseUserCsvRow({ 用户名: 'alice', 密码: 'password1' }, t, new Set()),
    ).toEqual({ ok: false, reason: 'admin.identity.users.importMissingContact' })
    expect(
      parseUserCsvRow(
        { 用户名: 'alice', 密码: 'password1', 手机号: '1', 角色: 'owner' },
        t,
        new Set(),
      ),
    ).toEqual({ ok: false, reason: 'admin.identity.users.importInvalidRole' })
  })

  it('校验失败的行不登记用户名，合法后同批次重复行被拒绝', () => {
    const seen = new Set<string>()
    expect(
      parseUserCsvRow({ 用户名: 'carol', 密码: 'short', 手机号: '1' }, t, seen).ok,
    ).toBe(false)
    expect(seen.size).toBe(0)
    expect(
      parseUserCsvRow({ 用户名: 'carol', 密码: 'password1', 手机号: '1' }, t, seen).ok,
    ).toBe(true)
    expect(
      parseUserCsvRow({ 用户名: 'carol', 密码: 'password1', 手机号: '1' }, t, seen),
    ).toEqual({ ok: false, reason: 'admin.identity.users.importDuplicateUsername' })
  })
})
