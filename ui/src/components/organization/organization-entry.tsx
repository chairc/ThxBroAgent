'use client'

import { useUiFeatures } from '@/hooks/use-ui-features'
import { useAuth } from '@/providers/auth-provider'
import { UserCenter } from '@/components/admin/user-center'
import { OrganizationConsole } from './organization-console'

/**
 * 组织管理入口
 *
 * 组织控制台开关开启时渲染独立组织控制台（/organization/** 接口）；
 * 关闭时组织管理员沿用现有组织管理界面（用户/角色/权限四分区，
 * 调用 /admin/** 接口），两者共用 /organization URL，仅界面随开关切换。
 * 平台管理员直接进入组织控制台（未开启时展示禁用说明）。
 */
export function OrganizationEntry() {
  const features = useUiFeatures()
  const { isOrgManager, isAdmin } = useAuth()

  if (isOrgManager && !isAdmin && !features.organization_console) {
    return <UserCenter mcpServers={[]} a2aServers={[]} />
  }
  return <OrganizationConsole />
}
