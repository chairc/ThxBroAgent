import { Suspense } from 'react'
import { SystemManagementPanel } from '@/components/admin/system-management-panel'

/**
 * 系统管理页
 *
 * 六视图: 用户管理 / MCP管理 / A2A管理 / 通用配置 / 模型供应商 / 内容治理
 * 入口: 左侧边栏「系统管理」导航项(仅管理员可见)
 * 路由守卫: /admin 路径需 admin/super_admin 角色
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
