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
 * 权限分类的展示文案映射
 *
 * 后端返回的分类是稳定标识（organization/asset/...），
 * 这里做一次显式映射，避免用模板字符串拼接动态文案键。
 */
export const PERMISSION_CATEGORY_LABELS: Readonly<Record<string, MessageKey>> = {
  page: 'admin.identity.permissions.category.page',
  organization: 'admin.identity.permissions.category.organization',
  asset: 'admin.identity.permissions.category.asset',
  library: 'admin.identity.permissions.category.library',
  session: 'admin.identity.permissions.category.session',
  admin: 'admin.identity.permissions.category.admin',
  billing: 'admin.identity.permissions.category.billing',
}

/**
 * 取权限分类的文案键
 *
 * Args:
 *   category: 后端分类标识
 *
 * Returns:
 *   文案键；未知分类返回 null（由调用方回退原始标识）
 */
export function permissionCategoryKey(category: string): MessageKey | null {
  return PERMISSION_CATEGORY_LABELS[category] ?? null
}
