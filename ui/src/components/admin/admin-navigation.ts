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
 * 系统管理导航模型
 *
 * 一级为大类(分段控件), 大类内为成员视图(二级分段控件);
 * 成员视图的取值即地址栏 `?tab=` 的取值, 与既有书签一一对应,
 * 因此这里只做"归类 + 解析", 不重命名任何历史取值。
 */

/** 成员视图取值(`?tab=`) */
export type AdminViewKey =
  | 'users'
  | 'assets'
  | 'services'
  | 'skills'
  | 'bots'
  | 'model'
  | 'toolpacks'
  | 'content'
  | 'reviews'
  | 'releases'
  | 'orphans'
  | 'drivequota'
  | 'config'

/** 一级大类取值 */
export type AdminGroupKey =
  | 'users'
  | 'skills'
  | 'bots'
  | 'capability'
  | 'content'
  | 'assets'
  | 'platform'

/** 大类内的成员视图 */
export type AdminNavView = Readonly<{
  value: AdminViewKey
  labelKey: MessageKey
}>

/** 一级大类(顺序即渲染顺序) */
export type AdminNavGroup = Readonly<{
  key: AdminGroupKey
  labelKey: MessageKey
  views: readonly AdminNavView[]
}>

/** 一级大类与成员视图 */
export const ADMIN_NAV_GROUPS: readonly AdminNavGroup[] = [
  {
    key: 'users',
    labelKey: 'admin.system.panel.view.users',
    views: [{ value: 'users', labelKey: 'admin.system.panel.view.users' }],
  },
  {
    key: 'skills',
    labelKey: 'admin.system.panel.view.skills',
    views: [{ value: 'skills', labelKey: 'admin.system.panel.view.skills' }],
  },
  {
    key: 'bots',
    labelKey: 'admin.system.panel.view.bots',
    views: [{ value: 'bots', labelKey: 'admin.system.panel.view.bots' }],
  },
  {
    key: 'capability',
    labelKey: 'admin.system.panel.group.capability',
    views: [
      { value: 'model', labelKey: 'admin.system.panel.view.model' },
      { value: 'services', labelKey: 'admin.system.panel.view.services' },
      { value: 'toolpacks', labelKey: 'admin.system.panel.view.toolpacks' },
    ],
  },
  {
    key: 'content',
    labelKey: 'admin.system.panel.group.content',
    views: [
      { value: 'content', labelKey: 'admin.system.panel.view.content' },
      { value: 'reviews', labelKey: 'admin.system.panel.view.reviews' },
    ],
  },
  {
    key: 'assets',
    labelKey: 'admin.system.panel.group.assets',
    views: [
      { value: 'assets', labelKey: 'admin.system.panel.view.assets' },
      { value: 'orphans', labelKey: 'admin.system.panel.view.orphans' },
      { value: 'drivequota', labelKey: 'admin.system.panel.view.drivequota' },
    ],
  },
  {
    key: 'platform',
    labelKey: 'admin.system.panel.group.platform',
    views: [
      { value: 'config', labelKey: 'admin.system.panel.view.config' },
      { value: 'releases', labelKey: 'admin.system.panel.view.releases' },
    ],
  },
]

/** 默认视图(无 `?tab=` 或取值非法时回退) */
export const DEFAULT_ADMIN_VIEW: AdminViewKey = 'users'

/** 成员视图 → 页面访问权限码 */
export const ADMIN_VIEW_PERMISSION_CODES: Readonly<Record<AdminViewKey, string>> = {
  users: 'page.admin.users',
  assets: 'page.admin.assets',
  services: 'page.admin.services',
  skills: 'page.admin.skills',
  bots: 'page.admin.bots',
  model: 'page.admin.model',
  toolpacks: 'page.admin.toolpacks',
  content: 'page.admin.content',
  reviews: 'page.admin.reviews',
  releases: 'page.admin.releases',
  orphans: 'page.admin.orphans',
  drivequota: 'page.admin.drivequota',
  config: 'page.admin.config',
}

/**
 * 旧版 `?tab=` 别名
 *
 * MCP/A2A/服务使用情况已合并为服务管理, 第三方登录已迁入通用配置;
 * 保留别名让既有书签仍可直达对应成员视图。
 */
export const LEGACY_ADMIN_VIEW_ALIASES: Readonly<Record<string, AdminViewKey>> = {
  mcp: 'services',
  a2a: 'services',
  usage: 'services',
  thirdparty: 'config',
}

/** 全部成员视图(按大类声明顺序) */
const ALL_ADMIN_VIEWS: readonly AdminViewKey[] = ADMIN_NAV_GROUPS.flatMap((group) =>
  group.views.map((view) => view.value),
)

/**
 * 把地址栏 `?tab=` 解析为成员视图
 *
 * Args:
 *   tab: 地址栏原始取值, 可为空
 *
 * Returns:
 *   合法的成员视图; 非法值回退默认视图
 */
export function parseAdminView(tab: string | null): AdminViewKey {
  const normalized = tab ? LEGACY_ADMIN_VIEW_ALIASES[tab] ?? tab : null
  return ALL_ADMIN_VIEWS.includes(normalized as AdminViewKey)
    ? (normalized as AdminViewKey)
    : DEFAULT_ADMIN_VIEW
}

/**
 * 按页面权限码与开关过滤出可见大类
 *
 * 可见性只由 `can(page.admin.*)` 与功能开关决定；超级管理员的 `can()` 恒真，
 * 因此无需再用身份布尔判断。仅管理组织（无任何平台页面码）时保留「用户」大类，
 * 由 UserCenter 内部提供组织四个模块。
 *
 * Args:
 *   options.isOrgManager: 是否至少管理一个组织
 *   options.libraryEnabled: 资料库开关是否开启
 *   options.can: 权限码判定函数（平台作用域）
 *
 * Returns:
 *   仅含可见成员的大类列表
 */
export function visibleAdminGroups(options: {
  isOrgManager?: boolean
  libraryEnabled: boolean
  can: (code: string) => boolean
}): AdminNavGroup[] {
  const isVisible = (view: AdminViewKey) => {
    if (!options.libraryEnabled && view === 'drivequota') return false
    return options.can(ADMIN_VIEW_PERMISSION_CODES[view])
  }

  const groups = ADMIN_NAV_GROUPS.map((group) => ({
    ...group,
    views: group.views.filter((view) => isVisible(view.value)),
  })).filter((group) => group.views.length > 0)

  if (options.isOrgManager && groups.length === 0) return [ADMIN_NAV_GROUPS[0]]
  return groups
}

/**
 * 把目标视图收敛到可见集合内
 *
 * Args:
 *   view: 期望展示的视图
 *   groups: 可见大类列表
 *
 * Returns:
 *   可见则原样返回; 不可见则回退首个可见大类的首个成员
 */
export function resolveAdminView(
  view: AdminViewKey,
  groups: readonly AdminNavGroup[],
): AdminViewKey {
  if (groups.some((group) => group.views.some((item) => item.value === view))) return view
  return groups[0]?.views[0]?.value ?? DEFAULT_ADMIN_VIEW
}

/**
 * 取视图所属大类
 *
 * Args:
 *   view: 成员视图
 *
 * Returns:
 *   所属大类; 未知视图回退首个大类
 */
export function adminGroupOf(view: AdminViewKey): AdminNavGroup {
  return (
    ADMIN_NAV_GROUPS.find((group) => group.views.some((item) => item.value === view)) ??
    ADMIN_NAV_GROUPS[0]
  )
}
