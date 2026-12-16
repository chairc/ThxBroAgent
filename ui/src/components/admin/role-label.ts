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

import type { MessageKey } from '@/i18n/types'

/**
 * 角色名称与描述的多语言映射
 *
 * 后端种子只有英文名称/描述，且这两类记录都可被数据层改写：
 * - 组织系统模板（owner/admin/member/reading_member）不可改名，按语言渲染；
 * - 平台身份角色（super_admin/admin/user）允许管理员改名，只有仍是默认英文名时才本地化。
 * 任何被改过的名称/描述都原样展示，避免覆盖管理员的编辑。
 */
type RoleTextEntry = Readonly<{
  name: string
  description: string
  nameKey: MessageKey
  descriptionKey: MessageKey
}>

/** 组织系统模板角色（与迁移 0010 的种子一致，不可改名） */
const TEMPLATE_ROLE_TEXT: Record<string, RoleTextEntry> = {
  owner: {
    name: 'Owner',
    description: 'Full control of the organization',
    nameKey: 'admin.identity.roles.template.owner.name',
    descriptionKey: 'admin.identity.roles.template.owner.description',
  },
  admin: {
    name: 'Admin',
    description: 'Manage members, roles and assets',
    nameKey: 'admin.identity.roles.template.admin.name',
    descriptionKey: 'admin.identity.roles.template.admin.description',
  },
  member: {
    name: 'Member',
    description: 'Use and edit organization assets',
    nameKey: 'admin.identity.roles.template.member.name',
    descriptionKey: 'admin.identity.roles.template.member.description',
  },
  reading_member: {
    name: 'Reading Member',
    description: 'Read-only access for members in training',
    nameKey: 'admin.identity.roles.template.readingMember.name',
    descriptionKey: 'admin.identity.roles.template.readingMember.description',
  },
}

/** 平台身份角色（与迁移 0011 的种子一致，可改名） */
const PLATFORM_ROLE_TEXT: Record<string, RoleTextEntry> = {
  super_admin: {
    name: 'Super Admin',
    description: 'Platform-wide administrator',
    nameKey: 'admin.identity.roles.platformDefault.superAdmin.name',
    descriptionKey: 'admin.identity.roles.platformDefault.superAdmin.description',
  },
  admin: {
    name: 'Platform Admin',
    description: 'Manages the platform with delegated permissions',
    nameKey: 'admin.identity.roles.platformDefault.admin.name',
    descriptionKey: 'admin.identity.roles.platformDefault.admin.description',
  },
  user: {
    name: 'Standard User',
    description: 'Uses authorized platform capabilities',
    nameKey: 'admin.identity.roles.platformDefault.user.name',
    descriptionKey: 'admin.identity.roles.platformDefault.user.description',
  },
}

/** 角色展示所需字段 */
export type RoleTextSource = Readonly<{
  key: string
  name: string
  description?: string
  scope?: string
  is_system?: boolean
}>

/** 按作用域取默认文案表 */
function textTable(scope?: string): Record<string, RoleTextEntry> {
  return scope === 'platform' ? PLATFORM_ROLE_TEXT : TEMPLATE_ROLE_TEXT
}

/**
 * 判断是否按默认文案渲染
 *
 * - 平台角色：只有名称仍是默认英文名才本地化（改名后展示管理员输入）；
 * - 组织角色：系统模板恒本地化；自定义角色不本地化；
 * - 缺少 `is_system` 的简表（成员角色、有效角色）按名称匹配兜底。
 */
function usesDefaultText(role: RoleTextSource, entry: RoleTextEntry): boolean {
  if (role.scope === 'platform') return role.name === entry.name
  if (role.is_system === true) return true
  if (role.is_system === false) return false
  return role.name === entry.name
}

/** 角色名称：默认英文名按语言渲染，被改过则原样展示 */
export function roleDisplayName(
  translate: (key: MessageKey) => string,
  role: RoleTextSource,
): string {
  const entry = textTable(role.scope)[role.key]
  if (!entry || !usesDefaultText(role, entry)) return role.name
  return translate(entry.nameKey)
}

/** 角色描述：默认英文描述按语言渲染，被改过则原样展示 */
export function roleDisplayDescription(
  translate: (key: MessageKey) => string,
  role: RoleTextSource,
): string {
  const entry = textTable(role.scope)[role.key]
  const description = role.description ?? ''
  if (!entry || !usesDefaultText(role, entry) || description !== entry.description) {
    return description
  }
  return translate(entry.descriptionKey)
}

/** 平台身份角色名（用于用户列表徽标/筛选，只传 key 与角色表名称） */
export function platformRoleName(
  translate: (key: MessageKey) => string,
  key: string,
  storedName: string,
): string {
  return roleDisplayName(translate, { key, name: storedName, scope: 'platform' })
}

/** 平台身份取值（`users.role`）的本地化名称，用于读不到角色表名称的场景 */
export function platformIdentityName(
  translate: (key: MessageKey) => string,
  key: string,
): string {
  const entry = PLATFORM_ROLE_TEXT[key]
  return entry ? translate(entry.nameKey) : key
}
