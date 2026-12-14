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
