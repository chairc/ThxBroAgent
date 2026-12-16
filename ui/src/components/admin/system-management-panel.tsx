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

import { useState, useCallback, useEffect, useRef } from 'react'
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
  type AdminViewKey,
} from './admin-navigation'
import { useAuth } from '@/providers/auth-provider'
import { useI18n } from '@/i18n/provider'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { useMotion } from '@/providers/motion-provider'
import { playContentEnter } from '@/lib/ui/motion-transition'

/**
 * 系统管理面板(主页容器)
 *
 * 导航已上移到左侧面板的管理台树形结构(大类 → 成员视图), 本组件只负责内容区:
 * - 当前成员视图由地址栏 ?tab= 驱动(如 /admin?tab=services);
 * - 权限与开关过滤沿用 `visibleAdminGroups`, 不可见视图回退首个可见成员;
 * - 服务管理内部仍按左侧标签切换 MCP / A2A / 服务使用情况。
 *
 * 懒加载+保持挂载策略:
 * - 首次进入某成员视图时才挂载组件(触发数据加载)
 * - 切换离开时通过CSS hidden隐藏而非卸载,避免重复请求
 * - 再次切回时无需重新加载,数据保持不变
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
  /** 已挂载的视图集合(懒加载:首次访问才挂载,之后保持) */
  const [mountedViews, setMountedViews] = useState<Set<AdminViewKey>>(() => new Set())
  /** 内容区容器: 视图切换时对其播放入场过渡, 不重建已挂载视图 */
  const contentRef = useRef<HTMLDivElement>(null)
  const { enabled: motionEnabled } = useMotion()

  /** 是否挂载该视图: 已访问过(保活) 或 当前视图 */
  const isMounted = (v: AdminViewKey) => v === view || mountedViews.has(v)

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

  // 保活: 记录 URL 驱动的当前视图, 切走后以 hidden 保留, 避免重复请求
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 记录 URL 驱动的当前视图属于外部事实源同步
    setMountedViews((prev) => {
      if (prev.has(view)) return prev
      const next = new Set(prev)
      next.add(view)
      return next
    })
  }, [view])

  // 视图切换动效: 保持各视图挂载状态, 只对内容容器播放一次与路由一致的入场过渡
  useEffect(() => {
    if (!motionEnabled) return
    playContentEnter(contentRef.current)
  }, [view, motionEnabled])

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

      {/* 内容区: 懒加载+保持挂载,切换tab时通过hidden隐藏而非卸载 */}
      <div ref={contentRef} className="flex-1 overflow-y-auto px-6 py-4">
        {isMounted('users') && (
          // h-full: 用户管理内部为「列表滚动 + 分页固定底部」布局, 需要占满内容区高度
          <div className={view === 'users' ? 'h-full' : 'hidden'}>
            <UserCenter mcpServers={mcpServers} a2aServers={a2aServers} />
          </div>
        )}
        {isMounted('services') && (
          // h-full: 服务管理为「左侧标签固定 + 右侧内容内滚动」布局, 需要占满内容区高度
          <div className={view === 'services' ? 'h-full' : 'hidden'}>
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
        {isMounted('config') && (
          // h-full: 通用配置同样为左侧标签固定 + 右侧内容内滚动
          <div className={view === 'config' ? 'h-full' : 'hidden'}>
            <GeneralConfig />
          </div>
        )}
        {isMounted('assets') && (
          <div className={view === 'assets' ? '' : 'hidden'}>
            <AssetOverview />
          </div>
        )}
        {isMounted('model') && (
          // h-full: 模型供应商为「左侧标签固定 + 右侧内容内滚动」布局
          <div className={view === 'model' ? 'h-full' : 'hidden'}>
            <ModelProvider />
          </div>
        )}
        {isMounted('content') && (
          <div className={view === 'content' ? '' : 'hidden'}>
            <ContentGovernance />
          </div>
        )}
        {isMounted('skills') && (
          // h-full: 技能管理内部为「列表滚动 + 分页固定底部」布局, 需要占满内容区高度
          <div className={view === 'skills' ? 'h-full' : 'hidden'}>
            <SkillManagement />
          </div>
        )}
        {isMounted('reviews') && (
          // h-full: 内容审核为「左侧标签固定 + 右侧内容内滚动」布局, 需要占满内容区高度
          <div className={view === 'reviews' ? 'h-full' : 'hidden'}>
            <ContentReview />
          </div>
        )}
        {isMounted('releases') && (
          <div className={view === 'releases' ? '' : 'hidden'}>
            <DesktopReleaseManager />
          </div>
        )}
        {isMounted('toolpacks') && (
          <div className={view === 'toolpacks' ? '' : 'hidden'}>
            <ToolPackManagement />
          </div>
        )}
        {isMounted('bots') && (
          <div className={view === 'bots' ? '' : 'hidden'}>
            <BotManagement canTransfer={isSuperAdmin} />
          </div>
        )}
        {isMounted('orphans') && (
          <div className={view === 'orphans' ? '' : 'hidden'}>
            <OrphanAssets />
          </div>
        )}
        {isMounted('drivequota') && (
          <div className={view === 'drivequota' ? 'h-full' : 'hidden'}>
            <DriveQuotaAdmin />
          </div>
        )}
      </div>
    </div>
  )
}
