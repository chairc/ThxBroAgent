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

/**
 * 我的服务的列表区
 *
 * 承载 MCP / A2A 服务卡片、空态与加载视图的渲染;
 * 权限门控、列表加载与增删改请求仍由 MyServices 持有
 */
import type { CSSProperties } from 'react'
import { Pencil, Trash } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { Switch } from '@/components/ui/switch'
import type { UserA2AServer, UserMCPServer } from '@/lib/api/types'
import { useI18n } from '@/i18n/provider'

/** 服务标签页标识 */
export type ServiceTab = 'mcp' | 'a2a'

/** 列表区的 props */
type MyServicesListViewProps = Readonly<{
  activeTab: ServiceTab
  loading: boolean
  refreshing: boolean
  motionEnabled: boolean
  mcpCount: number
  a2aCount: number
  visibleMcp: UserMCPServer[]
  visibleA2a: UserA2AServer[]
  canWriteMcp: boolean
  canWriteA2a: boolean
  onToggleMcp: (server: UserMCPServer) => void
  onToggleA2a: (server: UserA2AServer) => void
  onEditMcp: (server: UserMCPServer) => void
  onEditA2a: (server: UserA2AServer) => void
  onDeleteMcp: (server: UserMCPServer) => void
  onDeleteA2a: (server: UserA2AServer) => void
}>

/** MCP 服务卡片的 props */
type McpServiceCardProps = Readonly<{
  server: UserMCPServer
  index: number
  motionEnabled: boolean
  canWrite: boolean
  onToggle: (server: UserMCPServer) => void
  onEdit: (server: UserMCPServer) => void
  onDelete: (server: UserMCPServer) => void
}>

/** A2A 服务卡片的 props */
type A2aServiceCardProps = Readonly<{
  server: UserA2AServer
  index: number
  motionEnabled: boolean
  canWrite: boolean
  onToggle: (server: UserA2AServer) => void
  onEdit: (server: UserA2AServer) => void
  onDelete: (server: UserA2AServer) => void
}>

/**
 * 服务列表主内容区
 *
 * Args:
 *   props: 当前标签、加载/刷新态、可见服务与权限/操作回调
 */
export function MyServicesListView({
  activeTab,
  loading,
  refreshing,
  motionEnabled,
  mcpCount,
  a2aCount,
  visibleMcp,
  visibleA2a,
  canWriteMcp,
  canWriteA2a,
  onToggleMcp,
  onToggleA2a,
  onEditMcp,
  onEditA2a,
  onDeleteMcp,
  onDeleteA2a,
}: MyServicesListViewProps) {
  const { t } = useI18n()

  return (
    <RefreshableContent
      refreshing={refreshing && (mcpCount > 0 || a2aCount > 0)}
      className="min-h-0 flex-1"
      contentClassName="h-full overflow-auto p-4"
    >
      {loading && mcpCount === 0 && a2aCount === 0 ? (
        <p className="py-10 text-center text-sm text-muted-foreground">{t('common.loading')}</p>
      ) : activeTab === 'mcp' ? (
        visibleMcp.length === 0 ? (
          <EmptyHint text={t('services.list.emptyMcp')} motion={motionEnabled} />
        ) : (
          <div className="grid gap-3 lg:grid-cols-2">
            {visibleMcp.map((server, index) => (
              <McpServiceCard
                key={server.server_name}
                server={server}
                index={index}
                motionEnabled={motionEnabled}
                canWrite={canWriteMcp}
                onToggle={onToggleMcp}
                onEdit={onEditMcp}
                onDelete={onDeleteMcp}
              />
            ))}
          </div>
        )
      ) : visibleA2a.length === 0 ? (
        <EmptyHint text={t('services.list.emptyA2a')} motion={motionEnabled} />
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {visibleA2a.map((server, index) => (
            <A2aServiceCard
              key={server.id}
              server={server}
              index={index}
              motionEnabled={motionEnabled}
              canWrite={canWriteA2a}
              onToggle={onToggleA2a}
              onEdit={onEditA2a}
              onDelete={onDeleteA2a}
            />
          ))}
        </div>
      )}
    </RefreshableContent>
  )
}

/**
 * MCP 服务卡片
 *
 * Args:
 *   props: 服务数据、渲染序号、动画开关、写权限与启停/编辑/删除回调
 */
function McpServiceCard({
  server,
  index,
  motionEnabled,
  canWrite,
  onToggle,
  onEdit,
  onDelete,
}: McpServiceCardProps) {
  const { t } = useI18n()

  return (
    <div
      className={`rounded-lg border bg-card p-4${motionEnabled ? ' motion-list-item' : ''}`}
      style={
        motionEnabled
          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
          : undefined
      }
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="truncate font-medium">{server.server_name}</span>
            <Badge variant="outline">{server.auth_scheme}</Badge>
            {server.enabled ? (
              <Badge>{t('services.list.enabled')}</Badge>
            ) : (
              <Badge variant="secondary">{t('services.list.disabled')}</Badge>
            )}
          </div>
          <p className="mt-1 truncate text-xs text-muted-foreground">
            {server.description || t('services.list.noDescription')}
          </p>
          <p className="mt-1 truncate text-xs text-muted-foreground">{server.url}</p>
        </div>
        {canWrite && (
          <Switch checked={server.enabled} onCheckedChange={() => void onToggle(server)} />
        )}
      </div>
      <div className="mt-3 flex items-center justify-between text-xs text-muted-foreground">
        <span>
          {t('services.list.mcpMeta', {
            transport: server.transport,
            status: server.auth_configured
              ? t('services.list.authConfigured')
              : t('services.list.authNotConfigured'),
          })}
        </span>
        {canWrite && (
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="icon" onClick={() => onEdit(server)}>
              <Pencil className="h-4 w-4" />
            </Button>
            <Button variant="ghost" size="icon" onClick={() => onDelete(server)}>
              <Trash className="h-4 w-4 text-destructive" />
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}

/**
 * A2A 服务卡片
 *
 * Args:
 *   props: 服务数据、渲染序号、动画开关、写权限与启停/编辑/删除回调
 */
function A2aServiceCard({
  server,
  index,
  motionEnabled,
  canWrite,
  onToggle,
  onEdit,
  onDelete,
}: A2aServiceCardProps) {
  const { t } = useI18n()

  return (
    <div
      className={`rounded-lg border bg-card p-4${motionEnabled ? ' motion-list-item' : ''}`}
      style={
        motionEnabled
          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
          : undefined
      }
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="truncate font-medium">{server.name || server.id}</span>
            <Badge variant="outline">{server.auth_scheme}</Badge>
            {server.enabled ? (
              <Badge>{t('services.list.enabled')}</Badge>
            ) : (
              <Badge variant="secondary">{t('services.list.disabled')}</Badge>
            )}
          </div>
          <p className="mt-1 truncate text-xs text-muted-foreground">{server.base_url}</p>
        </div>
        {canWrite && (
          <Switch checked={server.enabled} onCheckedChange={() => void onToggle(server)} />
        )}
      </div>
      <div className="mt-3 flex items-center justify-between text-xs text-muted-foreground">
        <span>
          {t('services.list.credentials', {
            status: server.auth_configured
              ? t('services.list.authConfigured')
              : t('services.list.authNotConfigured'),
          })}
        </span>
        {canWrite && (
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="icon" onClick={() => onEdit(server)}>
              <Pencil className="h-4 w-4" />
            </Button>
            <Button variant="ghost" size="icon" onClick={() => onDelete(server)}>
              <Trash className="h-4 w-4 text-destructive" />
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}

/** 空列表提示 */
function EmptyHint({ text, motion }: { text: string; motion?: boolean }) {
  return (
    <div className={`flex flex-col items-center justify-center gap-2 py-16 text-sm text-muted-foreground${motion ? ' motion-fade-up' : ''}`}>
      <p>{text}</p>
    </div>
  )
}
