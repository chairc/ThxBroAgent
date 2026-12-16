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

import type { AdminPermission, AdminPermissionListData } from '@/lib/api/types'

/** 角色作用域（平台角色 / 组织角色） */
export type RolePermissionScope = 'platform' | 'organization'

/** 平台角色可配置权限码前缀：管理面 + 资产业务码 */
const PLATFORM_ROLE_CODE_PREFIXES = ['admin.', 'page.admin.', 'asset.'] as const
/** 平台角色精确允许的额外权限码（套餐与订阅管理） */
const PLATFORM_ROLE_EXACT_CODES = new Set(['billing.plan.manage'])
/** 组织角色可配置权限码前缀：组织面 + 资产业务码 */
const ORGANIZATION_ROLE_CODE_PREFIXES = ['org.', 'page.organization.', 'asset.'] as const

/**
 * 判断权限码是否属于指定角色作用域
 *
 * Args:
 *   code: 权限码
 *   scope: 角色作用域
 *
 * Returns:
 *   平台角色仅允许 admin.* / page.admin.* / asset.* / billing.plan.manage；
 *   组织角色仅允许 org.* / page.organization.* / asset.*
 */
export function isRolePermissionCode(code: string, scope: RolePermissionScope): boolean {
  if (scope === 'platform') {
    return PLATFORM_ROLE_EXACT_CODES.has(code)
      || PLATFORM_ROLE_CODE_PREFIXES.some((prefix) => code.startsWith(prefix))
  }
  return ORGANIZATION_ROLE_CODE_PREFIXES.some((prefix) => code.startsWith(prefix))
}

/**
 * 过滤角色已有权限码，仅保留当前作用域可见的码
 *
 * Args:
 *   codes: 角色已有权限码
 *   scope: 角色作用域
 *
 * Returns:
 *   过滤后的权限码列表
 */
export function filterRolePermissionCodes(
  codes: readonly string[],
  scope: RolePermissionScope,
): string[] {
  return codes.filter((code) => isRolePermissionCode(code, scope))
}

/**
 * 按角色作用域过滤权限目录（含分类映射与权限列表）
 *
 * Args:
 *   catalog: 原始权限目录，可为空
 *   scope: 角色作用域
 *
 * Returns:
 *   过滤后的权限目录；空目录返回 null
 */
export function filterRolePermissionCatalog(
  catalog: AdminPermissionListData | null,
  scope: RolePermissionScope,
): AdminPermissionListData | null {
  if (!catalog) return null
  const permissions = catalog.permissions.filter((item) => isRolePermissionCode(item.code, scope))
  const categories: Record<string, AdminPermission[]> = {}
  for (const [category, items] of Object.entries(catalog.categories)) {
    const filtered = items.filter((item) => isRolePermissionCode(item.code, scope))
    if (filtered.length > 0) categories[category] = filtered
  }
  return { ...catalog, permissions, categories }
}
