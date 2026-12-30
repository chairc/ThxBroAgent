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

import { useCallback, useEffect, useState } from 'react'
import { deferTask } from '@/lib/ui/defer'
import { Plus, Search } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { Input } from '@/components/ui/input'
import { SidebarTrigger, HEADER_SIDEBAR_TRIGGER_CLASS } from '@/components/ui/sidebar'
import { userServiceApi } from '@/lib/api'
import { useRefresh } from '@/hooks/use-refresh'
import { useAssetPermission } from '@/hooks/use-asset-permission'
import { AssetNoPermission, AssetReadonlyHint } from '@/components/asset-permission-gate'
import type { UserA2AServer, UserMCPServer } from '@/lib/api/types'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { A2aServiceDialog, McpServiceDialog } from './my-services-form-dialogs'
import { MyServicesListView, type ServiceTab } from './my-services-list'

/**
 * 解析 MCP 删除确认文案中的服务名
 *
 * Args:
 *   target: 待删除的 MCP 服务, 为 null 时返回空字符串
 *
 * Returns:
 *   MCP 服务名或空字符串
 */
function mcpDeleteName(target: UserMCPServer | null): string {
  return target?.server_name ?? ''
}

/**
 * 解析 A2A 删除确认文案中的服务名(优先 name, 回退 id)
 *
 * Args:
 *   target: 待删除的 A2A 服务, 为 null 时返回空字符串
 *
 * Returns:
 *   A2A 服务名、服务 ID 或空字符串
 */
function a2aDeleteName(target: UserA2AServer | null): string {
  return target?.name || target?.id || ''
}

/**
 * 我的服务(普通用户自助配置MCP/A2A)
 *
 * 只展示当前登录用户自建的服务,系统/平台全局配置不在此处出现;
 * 凭证仅显示脱敏值,编辑保存时回传脱敏值可保持原凭证不变。
 */
export function MyServices() {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const { canRead: canReadMcp, canWrite: canWriteMcp } = useAssetPermission(
    'asset.mcp.read',
    'asset.mcp.write',
  )
  const { canRead: canReadA2a, canWrite: canWriteA2a } = useAssetPermission(
    'asset.a2a.read',
    'asset.a2a.write',
  )
  const [tab, setTab] = useState<ServiceTab>('mcp')
  const [mcpServers, setMcpServers] = useState<UserMCPServer[]>([])
  const [a2aServers, setA2aServers] = useState<UserA2AServer[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')

  // ---------- 表单弹窗 ----------
  const [mcpDialogOpen, setMcpDialogOpen] = useState(false)
  const [editingMcp, setEditingMcp] = useState<UserMCPServer | null>(null)
  const [a2aDialogOpen, setA2aDialogOpen] = useState(false)
  const [editingA2a, setEditingA2a] = useState<UserA2AServer | null>(null)

  const [mcpDeleteTarget, setMcpDeleteTarget] = useState<UserMCPServer | null>(null)
  const [a2aDeleteTarget, setA2aDeleteTarget] = useState<UserA2AServer | null>(null)
  const [deleting, setDeleting] = useState(false)

  const loadAllowed = useCallback(async () => {
    if (!canReadMcp && !canReadA2a) return
    setLoading(true)
    try {
      const [mcpData, a2aData] = await Promise.all([
        canReadMcp ? userServiceApi.listMCPServers() : Promise.resolve(null),
        canReadA2a ? userServiceApi.listA2AServers() : Promise.resolve(null),
      ])
      if (mcpData) setMcpServers(mcpData.mcp_servers)
      if (a2aData) setA2aServers(a2aData.a2a_servers)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [canReadMcp, canReadA2a, t])

  useEffect(() => {
    if (!canReadMcp && !canReadA2a) return undefined
    deferTask(loadAllowed)
  }, [canReadMcp, canReadA2a, loadAllowed])

  const { refreshing, refresh } = useRefresh(loadAllowed)

  if (!canReadMcp && !canReadA2a) {
    return <AssetNoPermission />
  }

  const activeTab: ServiceTab = tab === 'mcp'
    ? (canReadMcp ? 'mcp' : 'a2a')
    : (canReadA2a ? 'a2a' : 'mcp')
  const canWriteActive = activeTab === 'mcp' ? canWriteMcp : canWriteA2a

  // ---------- MCP 操作 ----------
  const openCreateMcp = () => {
    if (!canWriteMcp) return
    setEditingMcp(null)
    setMcpDialogOpen(true)
  }

  const openEditMcp = (server: UserMCPServer) => {
    if (!canWriteMcp) return
    setEditingMcp(server)
    setMcpDialogOpen(true)
  }

  const toggleMcp = async (server: UserMCPServer) => {
    if (!canWriteMcp) return
    try {
      await userServiceApi.setMCPServerEnabled(server.server_name, !server.enabled)
      toast.success(
        t(server.enabled ? 'services.list.toastDisabled' : 'services.list.toastEnabled', {
          name: server.server_name,
        }),
      )
      await loadAllowed()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.actionFailed'))
    }
  }

  const deleteMcp = async () => {
    if (!canWriteMcp || !mcpDeleteTarget) return
    setDeleting(true)
    try {
      await userServiceApi.deleteMCPServer(mcpDeleteTarget.server_name)
      toast.success(t('services.mcp.deleted'))
      setMcpDeleteTarget(null)
      await loadAllowed()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.deleteFailed'))
    } finally {
      setDeleting(false)
    }
  }

  // ---------- A2A 操作 ----------
  const openCreateA2a = () => {
    if (!canWriteA2a) return
    setEditingA2a(null)
    setA2aDialogOpen(true)
  }

  const openEditA2a = (server: UserA2AServer) => {
    if (!canWriteA2a) return
    setEditingA2a(server)
    setA2aDialogOpen(true)
  }

  const toggleA2a = async (server: UserA2AServer) => {
    if (!canWriteA2a) return
    try {
      await userServiceApi.setA2AServerEnabled(server.id, !server.enabled)
      toast.success(
        t(server.enabled ? 'services.list.toastDisabled' : 'services.list.toastEnabled', {
          name: server.name || server.id,
        }),
      )
      await loadAllowed()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.actionFailed'))
    }
  }

  const deleteA2a = async () => {
    if (!canWriteA2a || !a2aDeleteTarget) return
    setDeleting(true)
    try {
      await userServiceApi.deleteA2AServer(a2aDeleteTarget.id)
      toast.success(t('services.a2a.deleted'))
      setA2aDeleteTarget(null)
      await loadAllowed()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.deleteFailed'))
    } finally {
      setDeleting(false)
    }
  }

  const keyword = search.trim().toLowerCase()
  const visibleMcp = mcpServers.filter((server) =>
    !keyword || [server.server_name, server.description, server.url]
      .some((value) => (value ?? '').toLowerCase().includes(keyword))
  )
  const visibleA2a = a2aServers.filter((server) =>
    !keyword || [server.name, server.id, server.base_url]
      .some((value) => (value ?? '').toLowerCase().includes(keyword))
  )

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between gap-3 border-b px-4 py-4">
        <div className="flex min-w-0 items-center gap-2">
          <SidebarTrigger className={HEADER_SIDEBAR_TRIGGER_CLASS} />
          <div className="min-w-0">
            <h1 className="text-xl font-semibold">{t('services.list.title')}</h1>
            <p className="text-xs text-muted-foreground">{t('services.list.subtitle')}</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <div className="relative hidden sm:block">
            <Search className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="w-56 pl-8"
              placeholder={t('services.list.searchPlaceholder')}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <Button variant="outline" size="icon" onClick={() => void refresh()} disabled={loading || refreshing}>
            <RefreshIcon spinning={refreshing} className="h-4 w-4" />
          </Button>
          {canWriteActive && (
            <Button onClick={activeTab === 'mcp' ? openCreateMcp : openCreateA2a}>
              <Plus className="mr-1 h-4 w-4" />
              {t('services.list.create', { name: activeTab === 'mcp' ? 'MCP' : 'A2A' })}
            </Button>
          )}
        </div>
      </div>

      <div className="flex gap-2 border-b px-4 py-2">
        {canReadMcp && (
          <Button
            variant={activeTab === 'mcp' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setTab('mcp')}
          >
            {t('services.list.tabMcp', { count: mcpServers.length })}
          </Button>
        )}
        {canReadA2a && (
          <Button
            variant={activeTab === 'a2a' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setTab('a2a')}
          >
            {t('services.list.tabA2a', { count: a2aServers.length })}
          </Button>
        )}
      </div>

      {!canWriteActive && <AssetReadonlyHint className="mx-4 mt-3" />}

      <MyServicesListView
        activeTab={activeTab}
        loading={loading}
        refreshing={refreshing}
        motionEnabled={motionEnabled}
        mcpCount={mcpServers.length}
        a2aCount={a2aServers.length}
        visibleMcp={visibleMcp}
        visibleA2a={visibleA2a}
        canWriteMcp={canWriteMcp}
        canWriteA2a={canWriteA2a}
        onToggleMcp={(server) => void toggleMcp(server)}
        onToggleA2a={(server) => void toggleA2a(server)}
        onEditMcp={openEditMcp}
        onEditA2a={openEditA2a}
        onDeleteMcp={setMcpDeleteTarget}
        onDeleteA2a={setA2aDeleteTarget}
      />

      {/* MCP 新增/编辑 */}
      {mcpDialogOpen && (
        <McpServiceDialog
          editing={editingMcp}
          canWrite={canWriteMcp}
          onClose={() => setMcpDialogOpen(false)}
          onSaved={loadAllowed}
        />
      )}

      {/* A2A 新增/编辑 */}
      {a2aDialogOpen && (
        <A2aServiceDialog
          editing={editingA2a}
          canWrite={canWriteA2a}
          onClose={() => setA2aDialogOpen(false)}
          onSaved={loadAllowed}
        />
      )}

      <ConfirmDialog
        open={mcpDeleteTarget !== null}
        onOpenChange={(open) => !open && setMcpDeleteTarget(null)}
        title={t('common.confirmDelete')}
        description={t('services.mcp.deleteConfirm', {
          name: mcpDeleteName(mcpDeleteTarget),
        })}
        confirmText={t('common.confirmDelete')}
        cancelText={t('common.cancel')}
        loading={deleting}
        onConfirm={() => void deleteMcp()}
      />
      <ConfirmDialog
        open={a2aDeleteTarget !== null}
        onOpenChange={(open) => !open && setA2aDeleteTarget(null)}
        title={t('common.confirmDelete')}
        description={t('services.a2a.deleteConfirm', {
          name: a2aDeleteName(a2aDeleteTarget),
        })}
        confirmText={t('common.confirmDelete')}
        cancelText={t('common.cancel')}
        loading={deleting}
        onConfirm={() => void deleteA2a()}
      />
    </div>
  )
}
