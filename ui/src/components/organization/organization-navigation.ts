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
 * 组织控制台导航模型
 *
 * 取值即地址栏 `?view=`；页面准入只依赖 `page.organization.*` 页面码。
 */
export type OrganizationViewKey = 'overview' | 'members' | 'roles' | 'permissions' | 'audit'

export type OrganizationNavView = Readonly<{
  value: OrganizationViewKey
  labelKey: MessageKey
}>

/** 默认视图 */
export const DEFAULT_ORGANIZATION_VIEW: OrganizationViewKey = 'overview'

/** 全部分区（顺序即渲染顺序） */
export const ORGANIZATION_VIEWS: readonly OrganizationNavView[] = [
  { value: 'overview', labelKey: 'organization.nav.overview' },
  { value: 'members', labelKey: 'organization.nav.members' },
  { value: 'roles', labelKey: 'organization.nav.roles' },
  { value: 'permissions', labelKey: 'organization.nav.permissions' },
  { value: 'audit', labelKey: 'organization.nav.audit' },
]

/** 分区 → 页面访问权限码 */
export const ORGANIZATION_VIEW_PERMISSION_CODES: Readonly<
  Record<OrganizationViewKey, string>
> = {
  overview: 'page.organization.overview',
  members: 'page.organization.members',
  roles: 'page.organization.roles',
  permissions: 'page.organization.permissions',
  audit: 'page.organization.audit',
}

/**
 * 解析地址栏分区取值
 *
 * Args:
 *   value: `?view=` 原始取值，可为空
 *
 * Returns:
 *   合法分区；非法值回退默认分区
 */
export function parseOrganizationView(value: string | null): OrganizationViewKey {
  return ORGANIZATION_VIEWS.some((item) => item.value === value)
    ? (value as OrganizationViewKey)
    : DEFAULT_ORGANIZATION_VIEW
}

/**
 * 按页面码过滤可见分区
 *
 * Args:
 *   can: 权限码判定函数
 *
 * Returns:
 *   可见分区列表；全部不可见时为空
 */
export function visibleOrganizationViews(
  can: (code: string) => boolean,
): OrganizationNavView[] {
  return ORGANIZATION_VIEWS.filter((item) => can(ORGANIZATION_VIEW_PERMISSION_CODES[item.value]))
}

/**
 * 把目标分区收敛到可见集合内
 *
 * Args:
 *   view: 期望分区
 *   visible: 可见分区列表
 *
 * Returns:
 *   可见则原样返回；否则回退首个可见分区
 */
export function resolveOrganizationView(
  view: OrganizationViewKey,
  visible: readonly OrganizationNavView[],
): OrganizationViewKey {
  if (visible.some((item) => item.value === view)) return view
  return visible[0]?.value ?? DEFAULT_ORGANIZATION_VIEW
}
