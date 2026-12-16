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

import { useI18n } from '@/i18n/provider'
import { PageHeader } from '@/components/ui/page-header'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { useAuth } from '@/providers/auth-provider'
import { UserCenter } from '@/components/admin/user-center'
import { OrganizationConsole } from './organization-console'

/**
 * 组织管理入口
 *
 * 组织控制台开关开启时渲染独立组织控制台（/organization/** 接口）；
 * 关闭时组织管理员沿用现有组织管理界面（用户/角色/权限四分区，
 * 调用 /admin/** 接口），标题区与原 /admin 完全一致，仅 URL 区分。
 * 平台管理员直接进入组织控制台（未开启时展示禁用说明）。
 */
export function OrganizationEntry() {
  const { t } = useI18n()
  const features = useUiFeatures()
  const { isOrgManager, isAdmin } = useAuth()

  if (isOrgManager && !isAdmin && !features.organization_console) {
    return (
      <div className="flex flex-col h-full">
        <PageHeader
          title={t('admin.system.panel.title')}
          description={t('admin.system.panel.description')}
        />
        <div className="flex-1 overflow-y-auto px-6 py-4">
          <div className="h-full">
            <UserCenter mcpServers={[]} a2aServers={[]} />
          </div>
        </div>
      </div>
    )
  }
  return <OrganizationConsole />
}
