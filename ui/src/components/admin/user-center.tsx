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

import { useCallback } from 'react'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { Building2 } from 'lucide-react'
import { toast } from 'sonner'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { useI18n } from '@/i18n/provider'
import { useAuth } from '@/providers/auth-provider'
import { useUiFeatures } from '@/hooks/use-ui-features'
import type { AdminA2AServer, AdminMCPServer } from '@/lib/api/types'
import { AdminSectionLayout, type AdminSectionTab } from './admin-section-layout'
import { UserManagement } from './user-management'
import { OrganizationUserManagement } from './org-user-management'
import { UserOrganizationPanel } from './user-organization-panel'
import { UserRolePanel } from './user-role-panel'
import { UserPermissionPanel } from './user-permission-panel'
import { UserPlanPanel } from './user-plan-panel'
import {
  parseUserCenterSection,
  resolveUserCenterSection,
  visibleUserCenterSections,
  USER_CENTER_SECTION_PERMISSION_CODES,
  type UserCenterSection,
} from './user-center-nav'

/**
 * 用户与组织域外壳
 *
 * 平台超管/平台管理员（/admin）：四模块 + 可选计划（计划对超管或持 billing.plan.manage 者可见）；
 * 组织 owner/admin（/organization）：仅四模块，且所有数据限定当前组织，顶部提供组织切换。
 * 组织管理员经 `/organization` 独立路由进入，不再落入 `/admin`。
 */
export function UserCenter({
  mcpServers,
  a2aServers,
}: {
  mcpServers: AdminMCPServer[]
  a2aServers: AdminA2AServer[]
}) {
  const { t } = useI18n()
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()
  const features = useUiFeatures()
  const {
    isAdmin, isSuperAdmin, can, isOrgManager, managedOrganizations, activeOrganization,
    switchOrganization,
  } = useAuth()

  const orgMode = isOrgManager && !isAdmin
  const activeOrg = activeOrganization
    ?? managedOrganizations[0]
    ?? null
  const scopeOrgId = orgMode ? (activeOrg?.org_id ?? null) : null

  // 平台模式按页面码过滤；组织管理模式由 UserCenter 内部四模块承接
  // 「计划」按超管或 billing.plan.manage（平台码）判定；「组织」按页面码判定（平台管理员持码只读查看）
  const sections = visibleUserCenterSections({
    orgMode,
    subscriptionPlan: features.subscription_plan,
  }).filter((item) => {
    if (orgMode) return true
    if (item.value === 'plans') return isSuperAdmin || can('billing.plan.manage')
    if (item.value === 'organizations') return isSuperAdmin || can('page.admin.organizations')
    const code = USER_CENTER_SECTION_PERMISSION_CODES[item.value]
    return code ? can(code) : false
  })
  const section = resolveUserCenterSection(
    parseUserCenterSection(searchParams.get('view')),
    sections,
  )

  /** 切换分区：写 URL（保留 ?tab=users），不使用本地状态避免与地址栏不一致 */
  const handleSectionChange = useCallback((next: UserCenterSection) => {
    const params = new URLSearchParams(searchParams.toString())
    params.set('tab', 'users')
    params.set('view', next)
    router.replace(`${pathname}?${params.toString()}`, { scroll: false })
  }, [pathname, router, searchParams])

  const changeOrganization = useCallback(async (orgId: string) => {
    try {
      await switchOrganization(orgId)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('admin.identity.org.switchFailed'))
    }
  }, [switchOrganization, t])

  // 平台单视图（无组织管理需求）时不渲染侧边栏
  if (!orgMode && sections.length <= 1) {
    if (sections.length === 1 && sections[0].value === 'plans') {
      return <UserPlanPanel />
    }
    return <UserManagement mcpServers={mcpServers} a2aServers={a2aServers} />
  }

  const tabs: AdminSectionTab<UserCenterSection>[] = sections.map((item) => ({
    value: item.value,
    label: t(item.labelKey),
    hint: item.hintKey ? t(item.hintKey) : undefined,
    icon: item.icon,
  }))

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      {orgMode && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-muted/30 px-3 py-2">
          <Building2 className="h-4 w-4 text-muted-foreground" aria-hidden />
          <span className="text-xs text-muted-foreground">
            {t('admin.identity.org.activeOrganization')}
          </span>
          <Select
            value={activeOrg?.org_id ?? ''}
            onValueChange={(value) => void changeOrganization(value)}
          >
            <SelectTrigger className="h-8 w-56">
              <SelectValue placeholder={t('admin.identity.org.selectOrganization')} />
            </SelectTrigger>
            <SelectContent>
              {managedOrganizations.map((org) => (
                <SelectItem key={org.org_id} value={org.org_id}>{org.name}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          {activeOrg && (
            <span className="text-xs text-muted-foreground">
              {activeOrg.roles.map((role) => role.name).join(', ')}
            </span>
          )}
        </div>
      )}
      <AdminSectionLayout
        ariaLabel={t('admin.identity.nav.aria')}
        tabs={tabs}
        value={section}
        onChange={handleSectionChange}
      >
        <div className="flex min-h-0 flex-1 flex-col">
          {section === 'users' && (scopeOrgId ? (
            <OrganizationUserManagement orgId={scopeOrgId} />
          ) : (
            <UserManagement
              mcpServers={mcpServers}
              a2aServers={a2aServers}
            />
          ))}
          {section === 'roles' && <UserRolePanel orgId={scopeOrgId} />}
          {section === 'permissions' && <UserPermissionPanel orgId={scopeOrgId} />}
          {section === 'organizations' && <UserOrganizationPanel orgId={scopeOrgId} />}
          {section === 'plans' && <UserPlanPanel />}
        </div>
      </AdminSectionLayout>
    </div>
  )
}
