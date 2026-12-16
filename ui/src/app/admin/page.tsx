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
import { SystemManagementPanel } from '@/components/admin/system-management-panel'

/**
 * 系统管理页
 *
 * 导航由左侧面板的管理台树形结构承担(大类 → 成员视图), 页面只渲染 `?tab=` 对应的内容;
 * 入口: 左侧边栏头像菜单「系统管理」(仅平台管理员可见, 组织管理员走 /organization)
 * 路由守卫: /admin 路径需 admin/super_admin 角色, 组织管理员被重定向到 /organization
 *
 * Suspense 边界: SystemManagementPanel 通过 useSearchParams 读取 ?tab= 作为当前视图,
 * App Router 要求使用该 Hook 的客户端组件外层有 Suspense, 否则静态预渲染时报 CSR bailout。
 */
export default function AdminPage() {
  return (
    <Suspense>
      <SystemManagementPanel />
    </Suspense>
  )
}
