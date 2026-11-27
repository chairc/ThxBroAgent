'use client'

import { useState, useCallback, useEffect } from 'react'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { PageHeader } from '@/components/ui/page-header'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { toast } from 'sonner'
import { adminApi } from '@/lib/api'
import type { AdminMCPServer, AdminA2AServer } from '@/lib/api/types'
import { UserManagement } from './user-management'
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
import { OrphanAssets } from './orphan-assets'
import { useAuth } from '@/providers/auth-provider'

type ViewType = 'users' | 'services' | 'assets' | 'config' | 'model' | 'content' | 'skills' | 'reviews' | 'orphans' | 'releases' | 'toolpacks' | 'bots'

const VIEW_OPTIONS: { value: ViewType; label: string }[] = [
  { value: 'users', label: '用户管理' },
  { value: 'assets', label: '资产总览' },
  { value: 'services', label: '服务管理' },
  { value: 'skills', label: '技能管理' },
  { value: 'bots', label: 'Bot 管理' },
  { value: 'model', label: '模型供应商' },
  { value: 'toolpacks', label: '工具包' },
  { value: 'content', label: '内容治理' },
  { value: 'reviews', label: '内容审核' },
  { value: 'releases', label: '版本管理' },
  { value: 'orphans', label: '孤儿资产' },
  { value: 'config', label: '通用配置' },
]

/** 默认视图(无 ?tab= 或取值非法时回退) */
const DEFAULT_VIEW: ViewType = 'users'

/** 仅超级管理员可见的视图(非超管拼 URL 也回退) */
const SUPER_ADMIN_VIEWS: ViewType[] = ['orphans', 'assets']

/** 旧版 ?tab= 别名: MCP/A2A/服务使用情况已合并为服务管理, 保留既有书签可达 */
const LEGACY_VIEW_ALIASES: Record<string, ViewType> = {
  mcp: 'services',
  a2a: 'services',
  usage: 'services',
}

/**
 * 把 URL 的 ?tab= 解析为视图
 *
 * 孤儿资产/资产总览仅超级管理员可见: 非超管即便手动拼 ?tab=orphans 或
 * ?tab=assets 也回退到默认视图, 与接口侧的超管校验保持一致,
 * 避免展示必然 403 的页面。
 */
function parseView(tab: string | null, allowSuperOnly: boolean): ViewType {
  const normalized = tab ? LEGACY_VIEW_ALIASES[tab] ?? tab : null
  if (!allowSuperOnly && normalized && SUPER_ADMIN_VIEWS.includes(normalized as ViewType)) {
    return DEFAULT_VIEW
  }
  return VIEW_OPTIONS.some((o) => o.value === normalized) ? (normalized as ViewType) : DEFAULT_VIEW
}

/**
 * 系统管理面板(主页容器)
 *
 * 视图切换用分段控件实现(与自动化页面风格统一,不引入Tabs依赖)
 * 视图: 用户管理 / 服务管理 / 资产总览 / 通用配置 / 模型供应商 / 内容治理 / 技能管理 / 内容审核 /
 * 版本管理 / 工具包 / Bot 管理 / 孤儿资产; 服务管理内部再按左侧标签切换 MCP / A2A / 服务使用情况,
 * 内容审核内部再按左侧标签切换技能审核
 *
 * URL 联动: 当前视图由地址栏 ?tab= 驱动(如 /admin?tab=services), 点击按钮只写 URL,
 * 刷新/收藏/前进后退均能回到对应视图; 无本地 view state 以避免与地址栏不一致。
 *
 * 懒加载+保持挂载策略:
 * - 首次切换到某视图时才挂载组件(触发数据加载)
 * - 切换离开时通过CSS hidden隐藏而非卸载,避免重复请求
 * - 再次切回时无需重新加载,数据保持不变
 *
 * 仅管理员/超管可访问(路由守卫 + 入口可见性双重控制)
 */
export function SystemManagementPanel() {
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()
  // URL 的 ?tab= 是当前视图的唯一事实源(默认 users, 非法值回退)。无本地 view state,
  // 天然支持刷新保持/收藏/前进后退, 也不会出现本地状态与地址栏不一致。
  const { user } = useAuth()
  const isSuperAdmin = user?.role === 'super_admin'
  const view = parseView(searchParams.get('tab'), isSuperAdmin)
  /** 已挂载的视图集合(懒加载:首次访问才挂载,之后保持) */
  const [mountedViews, setMountedViews] = useState<Set<ViewType>>(() => new Set())

  /** 是否挂载该视图: 已访问过(保活) 或 当前视图 */
  const isMounted = (v: ViewType) => v === view || mountedViews.has(v)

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
      toast.error('加载MCP服务列表失败')
    } finally {
      setMcpLoading(false)
    }
  }, [])

  const refreshA2AServers = useCallback(async () => {
    try {
      setA2aLoading(true)
      const data = await adminApi.listA2AServers()
      setA2aServers(data.a2a_servers || [])
    } catch {
      toast.error('加载A2A服务列表失败')
    } finally {
      setA2aLoading(false)
    }
  }, [])

  // 挂载时加载MCP/A2A服务数据(供各子视图共享)
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 挂载时拉取共享的MCP/A2A服务列表
    refreshMCPServers()
    refreshA2AServers()
  }, [refreshMCPServers, refreshA2AServers])

  const handleViewChange = useCallback((newView: ViewType) => {
    // 保活: 登记当前视图与目标视图(URL 直达的视图在切走后也需保留), 避免重复请求
    setMountedViews((prev) => {
      if (prev.has(view) && prev.has(newView)) return prev
      const next = new Set(prev)
      next.add(view)
      next.add(newView)
      return next
    })
    // 视图写入 URL: 用 replace 而非 push, 避免每切一次 tab 都留下一条历史记录
    router.replace(`${pathname}?tab=${newView}`, { scroll: false })
  }, [view, router, pathname])

  return (
    <div className="flex flex-col h-full">
      <PageHeader
        title="系统管理"
        description="管理用户权限、服务接入与使用、系统参数与内容治理"
        actions={
          isSuperAdmin ? (
            <span className="text-xs px-2 py-0.5 rounded bg-primary/10 text-primary font-medium">
              超级管理员
            </span>
          ) : undefined
        }
      />

      {/* 视图切换 */}
      <div className="px-6 py-3 border-b bg-background">
        <SegmentedControl
          options={isSuperAdmin
            ? VIEW_OPTIONS
            : VIEW_OPTIONS.filter((o) => !SUPER_ADMIN_VIEWS.includes(o.value))}
          value={view}
          onChange={handleViewChange}
          ariaLabel="系统管理视图"
        />
      </div>

      {/* 内容区: 懒加载+保持挂载,切换tab时通过hidden隐藏而非卸载 */}
      <div className="flex-1 overflow-y-auto px-6 py-4">
        {isMounted('users') && (
          // h-full: 用户管理内部为「列表滚动 + 分页固定底部」布局, 需要占满内容区高度
          <div className={view === 'users' ? 'h-full' : 'hidden'}>
            <UserManagement mcpServers={mcpServers} a2aServers={a2aServers} />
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
          <div className={view === 'model' ? '' : 'hidden'}>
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
      </div>
    </div>
  )
}
