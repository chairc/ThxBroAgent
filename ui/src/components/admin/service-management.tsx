'use client'

import { useMemo, useState } from 'react'
import { Activity, Network, Plug } from 'lucide-react'
import type { AdminMCPServer, AdminA2AServer } from '@/lib/api/types'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { AdminSectionLayout, type AdminSectionTab } from './admin-section-layout'
import { McpManagement } from './mcp-management'
import { A2aManagement } from './a2a-management'
import { UserServiceUsage } from './user-service-usage'

/** 服务管理左侧分类 */
type ServiceTabKey = 'mcp' | 'a2a' | 'usage'

/** 左侧竖向标签页配置(文案键, 渲染时按当前语言取译文) */
const SERVICE_TABS: {
  value: ServiceTabKey
  label: MessageKey
  hint: MessageKey
  icon: AdminSectionTab<ServiceTabKey>['icon']
}[] = [
  {
    value: 'mcp',
    label: 'admin.integrations.tabs.mcpLabel',
    hint: 'admin.integrations.tabs.mcpHint',
    icon: Plug,
  },
  {
    value: 'a2a',
    label: 'admin.integrations.tabs.a2aLabel',
    hint: 'admin.integrations.tabs.a2aHint',
    icon: Network,
  },
  {
    value: 'usage',
    label: 'admin.integrations.tabs.usageLabel',
    hint: 'admin.integrations.tabs.usageHint',
    icon: Activity,
  },
]

/** 服务管理接收的共享服务数据(由系统管理面板统一加载) */
type ServiceManagementProps = {
  mcpServers: AdminMCPServer[]
  mcpLoading: boolean
  refreshMCPServers: () => Promise<void>
  a2aServers: AdminA2AServer[]
  a2aLoading: boolean
  refreshA2AServers: () => Promise<void>
  /** 是否可转移服务所有权(仅超级管理员) */
  canTransfer: boolean
}

/**
 * 服务管理视图: 左侧竖向标签切换 MCP 管理 / A2A 管理 / 服务使用情况
 *
 * 布局与「通用配置」「技能管理」共用 AdminSectionLayout;
 * 子视图首次访问后通过 CSS hidden 保活, 切换时不再卸载, 避免搜索与列表状态丢失。
 */
export function ServiceManagement({
  mcpServers,
  mcpLoading,
  refreshMCPServers,
  a2aServers,
  a2aLoading,
  refreshA2AServers,
  canTransfer,
}: ServiceManagementProps) {
  const { t } = useI18n()
  const [activeTab, setActiveTab] = useState<ServiceTabKey>('mcp')
  /** 已挂载的分类(懒加载: 首次访问才挂载, 之后保持) */
  const [mountedTabs, setMountedTabs] = useState<Set<ServiceTabKey>>(() => new Set())

  const tabs = useMemo<AdminSectionTab<ServiceTabKey>[]>(
    () => SERVICE_TABS.map((tab) => ({ ...tab, label: t(tab.label), hint: t(tab.hint) })),
    [t],
  )

  /** 是否挂载该分类: 已访问过(保活) 或 当前分类 */
  const isMounted = (tab: ServiceTabKey) => tab === activeTab || mountedTabs.has(tab)

  const handleTabChange = (next: ServiceTabKey) => {
    if (next === activeTab) return
    setMountedTabs((prev) => new Set(prev).add(activeTab))
    setActiveTab(next)
  }

  return (
    <AdminSectionLayout
      ariaLabel={t('admin.integrations.tabs.ariaLabel')}
      tabs={tabs}
      value={activeTab}
      onChange={handleTabChange}
    >
      {isMounted('mcp') && (
        <div className={activeTab === 'mcp' ? 'min-h-0 flex-1 overflow-y-auto' : 'hidden'}>
          <McpManagement servers={mcpServers} loading={mcpLoading} onRefresh={refreshMCPServers} />
        </div>
      )}
      {isMounted('a2a') && (
        <div className={activeTab === 'a2a' ? 'min-h-0 flex-1 overflow-y-auto' : 'hidden'}>
          <A2aManagement servers={a2aServers} loading={a2aLoading} onRefresh={refreshA2AServers} />
        </div>
      )}
      {isMounted('usage') && (
        <div className={activeTab === 'usage' ? 'min-h-0 flex-1 overflow-y-auto' : 'hidden'}>
          <UserServiceUsage canTransfer={canTransfer} />
        </div>
      )}
    </AdminSectionLayout>
  )
}
