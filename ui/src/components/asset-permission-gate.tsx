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
import { Lock } from 'lucide-react'
import { useI18n } from '@/i18n/provider'
import { useAuth } from '@/providers/auth-provider'
import { cn } from '@/lib/utils'

/**
 * 前台无读码提示
 *
 * 居中展示无权限文案；页面应在无读码时渲染本组件并避免挂载数据请求组件。
 */
export function AssetNoPermission({ className }: Readonly<{ className?: string }>) {
  const { t } = useI18n()
  return (
    <div
      className={cn(
        'flex h-full min-h-40 items-center justify-center px-6 py-16 text-center text-sm text-muted-foreground',
        className,
      )}
      role="status"
    >
      {t('asset.permission.noRead')}
    </div>
  )
}

/**
 * 前台只读提示条
 *
 * 仅读码时展示，提示当前页面可查看但不可修改。
 */
export function AssetReadonlyHint({ className }: Readonly<{ className?: string }>) {
  const { t } = useI18n()
  return (
    <div
      className={cn(
        'flex items-center gap-2 rounded-lg border border-dashed bg-muted/30 px-3 py-2 text-xs text-muted-foreground',
        className,
      )}
      role="status"
    >
      <Lock className="size-3.5 shrink-0" />
      {t('asset.permission.readonly')}
    </div>
  )
}

/**
 * 前台读权限门控
 *
 * 缺少 `readCode` 时不挂载子节点（子组件不会触发任何请求），仅展示无权限提示。
 */
export function AssetPermissionGate({
  readCode,
  className,
  children,
}: Readonly<{
  readCode: string
  className?: string
  children: ReactNode
}>) {
  const { can } = useAuth()
  if (!can(readCode)) {
    return <AssetNoPermission className={className} />
  }
  return <>{children}</>
}
