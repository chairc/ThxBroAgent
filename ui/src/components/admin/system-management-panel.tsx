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

import { useState, useCallback, useEffect } from 'react'
import { useSearchParams } from 'next/navigation'
import { PageHeader } from '@/components/ui/page-header'
import { toast } from 'sonner'
import { adminApi } from '@/lib/api'
import type { AdminMCPServer, AdminA2AServer } from '@/lib/api/types'
import { UserCenter } from './user-center'
import { ServiceManagement } from './service-management'
import { GeneralConfig } from './general-config'
import { ModelProvider } from './model-provider'
import { ContentGovernance } from './content-governance'
import { SkillManagement } from './skill-management'
import { DesktopReleaseManager } from './desktop-release-manager'
import { ToolPackManagement } from './tool-pack-management'
import { BotManagement } from './bot-management'
import { AssetOverview } from './asset-overview'
import { ContentReview } from './content-review'
import { DriveQuotaAdmin } from './drive-quota-admin'
import { OrphanAssets } from './orphan-assets'
import {
  parseAdminView,
  resolveAdminView,
  visibleAdminGroups,
} from './admin-navigation'
import { useAuth } from '@/providers/auth-provider'
import { useI18n } from '@/i18n/provider'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { useMotion } from '@/providers/motion-provider'
import { cn } from '@/lib/utils'

/**
 * 系统管理面板(主页容器)
 *
 * 导航已上移到左侧面板的管理台树形结构(大类 → 成员视图), 本组件只负责内容区:
 * - 当前成员视图由地址栏 ?tab= 驱动(如 /admin?tab=services);
 * - 权限与开关过滤沿用 `visibleAdminGroups`, 不可见视图回退首个可见成员;
 * - 服务管理内部仍按左侧标签切换 MCP / A2A / 服务使用情况。
 *
 * 整页切换策略(与前台路由一致):
 * - 每次只渲染当前成员视图, 切换时旧视图卸载、新视图重新挂载;
 * - 内容区以视图为 key 重挂载并使用 `.motion-route` 入场类(与前台路由一致), PageHeader 保持稳定不参与重绘。
 *
 * 仅平台管理员/超管可访问(路由守卫 + 入口可见性双重控制); 组织管理员使用 /organization
 */
export function SystemManagementPanel() {
  const { t } = useI18n()
  const searchParams = useSearchParams()
  // URL 的 ?tab= 是当前视图的唯一事实源(取值非法回退默认, 不可见视图回退首个可见成员)。
  // 无本地 view state, 天然支持刷新保持/收藏/前进后退, 也不会出现本地状态与地址栏不一致。
  const { isAdmin, isSuperAdmin, can, isOrgManager } = useAuth()
  // 资料库开关关闭时隐藏配额视图, 避免进入必然 404 的面板
  const libraryEnabled = useUiFeatures().library
  const groups = visibleAdminGroups({ isOrgManager, libraryEnabled, can })
  const view = resolveAdminView(parseAdminView(searchParams.get('tab')), groups)
  const { enabled: motionEnabled } = useMotion()

  // MCP/A2A服务数据提升到父组件统一管理,避免各子视图重复请求
  const [mcpServers, setMcpServers] = useState<AdminMCPServer[]>([])
  const [a2aServers, setA2aServers] = useState<AdminA2AServer[]>([])
  const [mcpLoading, setMcpLoading] = useState(false)
  const [a2aLoading, setA2aLoading] = useState(false)

  const refreshMCPServers = useCallback(async () => {
    try {
      setMcpLoading(true)
      const data = await adminApi.listMCPServers()
      setMcpServers(data.mcp_servers || [])
    } catch {
      toast.error(t('admin.system.panel.mcpLoadFailed'))
    } finally {
      setMcpLoading(false)
    }
  }, [t])

  const refreshA2AServers = useCallback(async () => {
    try {
      setA2aLoading(true)
      const data = await adminApi.listA2AServers()
      setA2aServers(data.a2a_servers || [])
    } catch {
      toast.error(t('admin.system.panel.a2aLoadFailed'))
    } finally {
      setA2aLoading(false)
    }
  }, [t])

  // 挂载时加载MCP/A2A服务数据(供各子视图共享)；按读取码决定是否请求，组织管理员不访问平台资产接口
  const canReadMcp = can('admin.mcp.read')
  const canReadA2a = can('admin.a2a.read')
  useEffect(() => {
    if (!isAdmin) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 挂载时拉取共享的MCP/A2A服务列表
    if (canReadMcp) refreshMCPServers()
    if (canReadA2a) refreshA2AServers()
  }, [isAdmin, canReadMcp, canReadA2a, refreshMCPServers, refreshA2AServers])

  return (
    <div className="flex flex-col h-full">
      <PageHeader
        title={t('admin.system.panel.title')}
        description={t('admin.system.panel.description')}
        actions={
          isSuperAdmin ? (
            <span className="text-xs px-2 py-0.5 rounded bg-primary/10 text-primary font-medium">
              {t('admin.system.role.superAdmin')}
            </span>
          ) : undefined
        }
      />

      {/* 内容区: 仅渲染当前视图; key 随视图变化使内容整块重挂载, motion-route 对齐前台路由入场 */}
      <div
        key={view}
        className={cn('flex-1 overflow-y-auto px-6 py-4', motionEnabled && 'motion-route')}
      >
        {view === 'users' && (
          // h-full: 用户管理内部为「列表滚动 + 分页固定底部」布局, 需要占满内容区高度
          <div className="h-full">
            <UserCenter mcpServers={mcpServers} a2aServers={a2aServers} />
          </div>
        )}
        {view === 'services' && (
          // h-full: 服务管理为「左侧标签固定 + 右侧内容内滚动」布局, 需要占满内容区高度
          <div className="h-full">
            <ServiceManagement
              mcpServers={mcpServers}
              mcpLoading={mcpLoading}
              refreshMCPServers={refreshMCPServers}
              a2aServers={a2aServers}
              a2aLoading={a2aLoading}
              refreshA2AServers={refreshA2AServers}
              canTransfer={isSuperAdmin}
            />
          </div>
        )}
        {view === 'config' && (
          // h-full: 通用配置同样为左侧标签固定 + 右侧内容内滚动
          <div className="h-full">
            <GeneralConfig />
          </div>
        )}
        {view === 'assets' && (
          // h-full: 资产总览内部为「列表滚动 + 分页固定底部」布局, 需要占满内容区高度
          <div className="h-full">
            <AssetOverview />
          </div>
        )}
        {view === 'model' && (
          // h-full: 模型供应商为「左侧标签固定 + 右侧内容内滚动」布局
          <div className="h-full">
            <ModelProvider />
          </div>
        )}
        {view === 'content' && (
          // h-full: 内容治理内部为「列表滚动 + 分页固定底部」布局, 需要占满内容区高度
          <div className="h-full">
            <ContentGovernance />
          </div>
        )}
        {view === 'skills' && (
          // h-full: 技能管理内部为「列表滚动 + 分页固定底部」布局, 需要占满内容区高度
          <div className="h-full">
            <SkillManagement />
          </div>
        )}
        {view === 'reviews' && (
          // h-full: 内容审核为「左侧标签固定 + 右侧内容内滚动」布局, 需要占满内容区高度
          <div className="h-full">
            <ContentReview />
          </div>
        )}
        {view === 'releases' && (
          // h-full: 桌面端版本管理内部为「历史列表滚动 + 分页固定底部」布局, 需要占满内容区高度
          <div className="h-full">
            <DesktopReleaseManager />
          </div>
        )}
        {view === 'toolpacks' && (
          <div>
            <ToolPackManagement />
          </div>
        )}
        {view === 'bots' && (
          <div>
            <BotManagement canTransfer={isSuperAdmin} />
          </div>
        )}
        {view === 'orphans' && (
          <div>
            <OrphanAssets />
          </div>
        )}
        {view === 'drivequota' && (
          <div className="h-full">
            <DriveQuotaAdmin />
          </div>
        )}
      </div>
    </div>
  )
}
