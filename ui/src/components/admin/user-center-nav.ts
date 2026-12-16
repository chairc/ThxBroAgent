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

import {
  Building2,
  CreditCard,
  KeyRound,
  ShieldCheck,
  Users,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { MessageKey } from '@/i18n/types'

/**
 * 用户与组织域侧边栏模型
 *
 * 四个必备分区：用户 / 角色 / 权限 / 组织；订阅计划作为开关开启后的附加分区。
 * 分区取值同时是地址栏 `view` 参数取值；旧取值 `members` / `overview` 映射到「用户」。
 */

/** 分区取值(`?tab=users&view=`) */
export type UserCenterSection =
  | 'users'
  | 'roles'
  | 'permissions'
  | 'organizations'
  | 'plans'

/** 分区导航项 */
export type UserCenterNavItem = Readonly<{
  value: UserCenterSection
  labelKey: MessageKey
  hintKey?: MessageKey
  icon: LucideIcon
}>

/** 默认分区（旧书签无 view 时的落点） */
export const DEFAULT_USER_CENTER_SECTION: UserCenterSection = 'users'

/**
 * 平台分区 → 页面访问权限码
 *
 * 组织管理模式不使用该映射：组织角色/权限由 `org.*` 动作码判定。
 * 「计划」不对应页面码，按订阅开关 + `billing.plan.manage`（超管直通）单独控制。
 */
export const USER_CENTER_SECTION_PERMISSION_CODES: Readonly<
  Partial<Record<UserCenterSection, string>>
> = {
  users: 'page.admin.users',
  roles: 'page.admin.roles',
  permissions: 'page.admin.permissions',
  organizations: 'page.admin.organizations',
}

/** 旧版分区取值别名 */
const LEGACY_SECTIONS: Readonly<Record<string, UserCenterSection>> = {
  members: 'users',
  overview: 'users',
}

/** 全部分区（顺序即渲染顺序） */
export const USER_CENTER_SECTIONS: readonly UserCenterNavItem[] = [
  { value: 'users', labelKey: 'admin.identity.nav.users', icon: Users },
  {
    value: 'roles',
    labelKey: 'admin.identity.nav.roles',
    hintKey: 'admin.identity.roles.description',
    icon: ShieldCheck,
  },
  {
    value: 'permissions',
    labelKey: 'admin.identity.nav.permissions',
    hintKey: 'admin.identity.permissions.description',
    icon: KeyRound,
  },
  {
    value: 'organizations',
    labelKey: 'admin.identity.nav.organizations',
    hintKey: 'admin.identity.org.description',
    icon: Building2,
  },
  { value: 'plans', labelKey: 'admin.identity.nav.plans', icon: CreditCard },
]

/**
 * 解析地址栏分区取值
 *
 * Args:
 *   value: `view` 原始取值，可为空
 *
 * Returns:
 *   合法分区；旧取值映射到新分区；未知值回退默认分区
 */
export function parseUserCenterSection(value: string | null): UserCenterSection {
  const normalized = value ? (LEGACY_SECTIONS[value] ?? value) : null
  return USER_CENTER_SECTIONS.some((item) => item.value === normalized)
    ? (normalized as UserCenterSection)
    : DEFAULT_USER_CENTER_SECTION
}

/**
 * 按开关与作用域过滤可见分区
 *
 * 组织管理模式只保留用户/角色/权限/组织四个分区；
 * 平台管理模式在订阅计划开关开启时追加「计划」。
 *
 * Args:
 *   options.orgMode: 是否为组织 owner/admin 的组织管理模式
 *   options.subscriptionPlan: 订阅计划开关
 *
 * Returns:
 *   可见分区列表；「用户」始终可见
 */
export function visibleUserCenterSections(options: {
  orgMode?: boolean
  subscriptionPlan?: boolean
}): UserCenterNavItem[] {
  return USER_CENTER_SECTIONS.filter((item) => {
    if (item.value === 'users') return true
    if (item.value === 'plans') return Boolean(options.subscriptionPlan) && !options.orgMode
    return true
  })
}

/**
 * 把目标分区收敛到可见集合内
 *
 * Args:
 *   section: 期望分区
 *   visible: 可见分区列表
 *
 * Returns:
 *   可见则原样返回；不可见则回退首个可见分区
 */
export function resolveUserCenterSection(
  section: UserCenterSection,
  visible: readonly UserCenterNavItem[],
): UserCenterSection {
  if (visible.some((item) => item.value === section)) return section
  return visible[0]?.value ?? DEFAULT_USER_CENTER_SECTION
}
