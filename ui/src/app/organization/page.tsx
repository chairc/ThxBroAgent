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

import { Suspense } from 'react'
import { OrganizationEntry } from '@/components/organization/organization-entry'

/**
 * 组织管理页
 *
 * 组织管理员/所有者的独立管理路由（URL 与平台管理 /admin 区分）：
 * - `ORGANIZATION_CONSOLE_ENABLED=on` 时渲染独立组织控制台；
 * - 关闭时沿用现有组织管理界面（样式与原 /admin 组织模式一致）。
 * 入口：左侧头像菜单「系统管理」（组织管理员跳转本路由）。
 * 子组件读取 `?view=` / `?tab=`，需要 Suspense 边界。
 */
export default function OrganizationPage() {
  return (
    <Suspense>
      <OrganizationEntry />
    </Suspense>
  )
}
