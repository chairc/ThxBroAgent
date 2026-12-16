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
 * 前台路由访问控制规则
 *
 * 将前台页面路径映射到 asset 读权限码（满足任一读码即可进入）；
 * 仅用于前台 UI 入口与页面访问控制，不替代后端接口鉴权。
 * `/admin`、`/organization` 由 AuthGuard 单独守卫，公共页与未知路径不在此表内。
 */

/** 单条前台路由访问规则 */
export type FrontendRouteRule = Readonly<{
  /** 路径或路径前缀 */
  path: string
  /** 是否仅精确匹配（根路径 `/` 使用） */
  exact?: boolean
  /** 满足任一读码即可访问 */
  anyOf: readonly string[]
}>

/** 前台路由 → asset 读码规则表 */
export const FRONTEND_ROUTE_RULES: readonly FrontendRouteRule[] = [
  { path: '/', exact: true, anyOf: ['asset.task.read'] },
  { path: '/sessions', anyOf: ['asset.task.read'] },
  { path: '/tasks', anyOf: ['asset.task.overview.read'] },
  { path: '/automation', anyOf: ['asset.automation.read'] },
  { path: '/knowledge', anyOf: ['asset.library.knowledge.read'] },
  {
    path: '/library',
    anyOf: ['asset.library.knowledge.read', 'asset.library.drive.read'],
  },
  { path: '/skills', anyOf: ['asset.skill.read'] },
  { path: '/bots', anyOf: ['asset.bot.read'] },
  { path: '/services', anyOf: ['asset.mcp.read', 'asset.a2a.read'] },
]

/**
 * 解析路径对应的前台路由访问规则
 *
 * Args:
 *   pathname: 当前路径（不含查询参数）
 *
 * Returns:
 *   命中的规则；非前台受控路径返回 null
 */
export function resolveFrontendRouteAccess(pathname: string): FrontendRouteRule | null {
  if (!pathname) return null
  for (const rule of FRONTEND_ROUTE_RULES) {
    if (rule.exact) {
      if (pathname === rule.path) return rule
      continue
    }
    if (pathname === rule.path || pathname.startsWith(`${rule.path}/`)) {
      return rule
    }
  }
  return null
}

/**
 * 判断当前用户是否可访问指定前台路径
 *
 * Args:
 *   pathname: 当前路径（不含查询参数）
 *   can: 权限码判定函数（沿用 useAuth().can 的平台/当前组织作用域语义）
 *
 * Returns:
 *   受控路由缺少对应读码时返回 false；非受控路径返回 true
 */
export function canAccessFrontendRoute(
  pathname: string,
  can: (code: string) => boolean,
): boolean {
  const rule = resolveFrontendRouteAccess(pathname)
  if (!rule) return true
  return rule.anyOf.some((code) => can(code))
}
