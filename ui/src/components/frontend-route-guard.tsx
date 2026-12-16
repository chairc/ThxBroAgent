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

'use client'

import type { ReactNode } from 'react'
import { usePathname } from 'next/navigation'
import { AssetNoPermission } from '@/components/asset-permission-gate'
import { canAccessFrontendRoute } from '@/lib/access/frontend-route-access'
import { useAuth } from '@/providers/auth-provider'

/**
 * 前台路由访问门控
 *
 * 在布局层按当前路径校验 asset 读码：缺少读码时不挂载页面子节点并展示无权限提示，
 * 覆盖直接输入 URL / 浏览器前进后退 / 快捷键跳转等入口；`/admin` 与 `/organization`
 * 由 AuthGuard 单独守卫，公共页不在受控规则内。
 */
export function FrontendRouteGuard({ children }: Readonly<{ children: ReactNode }>) {
  const pathname = usePathname()
  const { can } = useAuth()
  if (!canAccessFrontendRoute(pathname || '', can)) {
    return <AssetNoPermission className="h-auto" />
  }
  return <>{children}</>
}
