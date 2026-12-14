'use client'

import type { ReactNode } from 'react'
import { useAuth } from '@/providers/auth-provider'

/**
 * 按权限码显隐子节点
 *
 * 只控制前端可见性，不构成安全边界：缺少权限时服务端同码校验仍返回 403。
 */
export function PermissionGate({
  code,
  orgId,
  fallback = null,
  children,
}: {
  /** 所需权限码（`${resource}.${action}` 或 `page.*`） */
  code: string
  /** 组织作用域 ID；缺省按平台或当前组织判定 */
  orgId?: string
  /** 无权限时的替代内容 */
  fallback?: ReactNode
  children: ReactNode
}) {
  const { can } = useAuth()
  return <>{can(code, orgId) ? children : fallback}</>
}
