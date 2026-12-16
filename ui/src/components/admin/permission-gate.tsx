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
