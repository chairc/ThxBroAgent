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

/**
 * 用户 CSV 导入行解析
 *
 * 纯函数模块：按本地化表头或英文键读取字段，校验必填项、密码长度、
 * 联系方式与角色，并在通过后登记用户名用于同批次去重。
 */

import type { MessageKey, MessageParams } from '@/i18n/types'
import type { CsvRowResult } from './csv-import-dialog'

/** 翻译函数签名（与 I18nContext 的 t 一致） */
export type UserCsvImportTranslate = (key: MessageKey, params?: MessageParams) => string

/** 可导入的平台角色 */
export type UserCsvImportRole = 'user' | 'admin'

/** 单行解析成功后的用户创建参数 */
export type UserCsvImportValue = Readonly<{
  username: string
  password: string
  phone: string
  email: string
  role: UserCsvImportRole
}>

/** 读取字段：优先本地化表头，其次英文键 */
function readField(
  record: Record<string, string>,
  header: string,
  fallbackKey: string,
): string {
  return (record[header] || record[fallbackKey] || '').trim()
}

/** 读取角色原始值：优先本地化表头，其次 role 键，默认 user */
function readRawRole(record: Record<string, string>, t: UserCsvImportTranslate): string {
  const header = t('admin.identity.users.csvRole')
  return (record[header] || record.role || 'user').trim().toLowerCase()
}

/** 角色规范化为可导入值，非法值返回 null */
function resolveImportRole(
  rawRole: string,
  t: UserCsvImportTranslate,
): UserCsvImportRole | null {
  const adminLabel = t('admin.users.role.admin').toLowerCase()
  const userLabel = t('admin.users.role.user').toLowerCase()
  if (rawRole === 'admin' || rawRole === adminLabel) return 'admin'
  if (rawRole === 'user' || rawRole === userLabel) return 'user'
  return null
}

/**
 * 解析用户 CSV 导入单行
 *
 * Args:
 *   record: 单行 CSV 记录（键为表头）
 *   t: 翻译函数
 *   seenUsernames: 当前导入批次已通过校验的用户名集合
 *
 * Returns:
 *   解析结果；校验失败时返回可读原因
 *
 * Side Effects:
 *   校验通过时把用户名加入 seenUsernames
 */
export function parseUserCsvRow(
  record: Record<string, string>,
  t: UserCsvImportTranslate,
  seenUsernames: Set<string>,
): CsvRowResult<UserCsvImportValue> {
  const username = readField(record, t('admin.identity.users.csvUsername'), 'username')
  const password = readField(record, t('admin.identity.users.csvPassword'), 'password')
  const email = readField(record, t('admin.identity.users.csvEmail'), 'email')
  const phone = readField(record, t('admin.identity.users.csvPhone'), 'phone')
  if (!username) {
    return {
      ok: false,
      reason: t('admin.identity.org.importMissing', {
        field: t('admin.identity.users.csvUsername'),
      }),
    }
  }
  if (seenUsernames.has(username)) {
    return { ok: false, reason: t('admin.identity.users.importDuplicateUsername') }
  }
  if (password.length < 8) {
    return { ok: false, reason: t('admin.identity.users.importPasswordTooShort') }
  }
  if (!phone && !email) {
    return { ok: false, reason: t('admin.identity.users.importMissingContact') }
  }
  const role = resolveImportRole(readRawRole(record, t), t)
  if (!role) {
    return { ok: false, reason: t('admin.identity.users.importInvalidRole') }
  }
  seenUsernames.add(username)
  return { ok: true, value: { username, password, phone, email, role } }
}
