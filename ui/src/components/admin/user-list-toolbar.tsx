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
 * 用户管理列表工具栏
 *
 * 承载搜索、角色筛选、MCP/A2A 服务筛选、创建/导入入口、导出刷新与总数提示；
 * 筛选条件与操作回调由用户管理视图注入，服务下拉选项由父组件传入的服务列表派生。
 */
import { useMemo } from 'react'
import { Plus, Search, Upload } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type { AdminA2AServer, AdminMCPServer, UserRole } from '@/lib/api/types'
import { AdminExportRefreshActions } from './admin-export-refresh-actions'

const ROLE_FILTER_OPTIONS: { value: UserRole | 'all'; labelKey: MessageKey }[] = [
  { value: 'all', labelKey: 'admin.users.roleFilter.all' },
  { value: 'super_admin', labelKey: 'admin.users.role.superAdmin' },
  { value: 'admin', labelKey: 'admin.users.role.admin' },
  { value: 'user', labelKey: 'admin.users.role.user' },
]

type UserListToolbarProps = Readonly<{
  searchInput: string
  onSearchInputChange: (value: string) => void
  canReadUsers: boolean
  canWriteUsers: boolean
  roleFilter: UserRole | 'all'
  onRoleFilterChange: (value: UserRole | 'all') => void
  roleLabel: (role: UserRole) => string
  mcpFilter: string
  onMcpFilterChange: (value: string) => void
  a2aFilter: string
  onA2aFilterChange: (value: string) => void
  mcpServers: AdminMCPServer[]
  a2aServers: AdminA2AServer[]
  onCreateUser: () => void
  onImport: () => void
  onExport: () => void
  onRefresh: () => void
  refreshing: boolean
  loading: boolean
  total: number
}>

export function UserListToolbar({
  searchInput,
  onSearchInputChange,
  canReadUsers,
  canWriteUsers,
  roleFilter,
  onRoleFilterChange,
  roleLabel,
  mcpFilter,
  onMcpFilterChange,
  a2aFilter,
  onA2aFilterChange,
  mcpServers,
  a2aServers,
  onCreateUser,
  onImport,
  onExport,
  onRefresh,
  refreshing,
  loading,
  total,
}: UserListToolbarProps) {
  const { t } = useI18n()
  // MCP/A2A筛选下拉选项由父组件传入的服务列表派生(仅展示平台类服务)
  const mcpOptions = useMemo(() =>
    mcpServers.filter(s => s.category === 'platform').map(s => ({ value: s.server_name, label: s.platform_name || s.server_name }))
  , [mcpServers])
  const a2aOptions = useMemo(() =>
    a2aServers.filter(s => s.category === 'platform').map(s => ({ value: s.id, label: s.platform_name || s.id }))
  , [a2aServers])

  return (
    <div className="flex shrink-0 items-center gap-3 flex-wrap">
      <div className="relative flex-1 min-w-[200px] max-w-xs">
        <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
        <Input
          placeholder={t('admin.users.toolbar.searchPlaceholder')}
          value={searchInput}
          onChange={(e) => onSearchInputChange(e.target.value)}
          className="pl-8"
        />
      </div>
      {/* 角色筛选(服务端,按 admin.users.read 权限展示) */}
      {canReadUsers && (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" size="sm" className="cursor-pointer focus-visible:ring-0">
            {roleFilter === 'all'
              ? t('admin.users.roleFilter.all')
              : roleLabel(roleFilter)}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          {ROLE_FILTER_OPTIONS.map((opt) => (
            <DropdownMenuItem
              key={opt.value}
              onClick={() => onRoleFilterChange(opt.value)}
              className="cursor-pointer"
            >
              {opt.value === 'all' ? t(opt.labelKey) : roleLabel(opt.value)}
            </DropdownMenuItem>
          ))}
          </DropdownMenuContent>
      </DropdownMenu>
      )}
      {/* MCP服务筛选(服务端,按 admin.users.read 权限展示) */}
      {canReadUsers && (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" size="sm" className="cursor-pointer focus-visible:ring-0">
            {mcpFilter
              ? mcpOptions.find((o) => o.value === mcpFilter)?.label
                || t('admin.users.toolbar.mcpFilterFallback')
              : t('admin.users.toolbar.allMcp')}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuItem
            onClick={() => onMcpFilterChange('')}
            className="cursor-pointer"
          >
            {t('admin.users.toolbar.allMcp')}
          </DropdownMenuItem>
          {mcpOptions.length === 0 ? (
            <DropdownMenuItem disabled>{t('admin.users.toolbar.noPlatformMcp')}</DropdownMenuItem>
          ) : (
            mcpOptions.map((opt) => (
              <DropdownMenuItem
                key={opt.value}
                onClick={() => onMcpFilterChange(opt.value)}
                className="cursor-pointer"
              >
                {opt.label}
              </DropdownMenuItem>
            ))
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      )}
      {/* A2A服务筛选(服务端,按 admin.users.read 权限展示) */}
      {canReadUsers && (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" size="sm" className="cursor-pointer focus-visible:ring-0">
            {a2aFilter
              ? a2aOptions.find((o) => o.value === a2aFilter)?.label
                || t('admin.users.toolbar.a2aFilterFallback')
              : t('admin.users.toolbar.allA2a')}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuItem
            onClick={() => onA2aFilterChange('')}
            className="cursor-pointer"
          >
            {t('admin.users.toolbar.allA2a')}
          </DropdownMenuItem>
          {a2aOptions.length === 0 ? (
            <DropdownMenuItem disabled>{t('admin.users.toolbar.noPlatformA2a')}</DropdownMenuItem>
          ) : (
            a2aOptions.map((opt) => (
              <DropdownMenuItem
                key={opt.value}
                onClick={() => onA2aFilterChange(opt.value)}
                className="cursor-pointer"
              >
                {opt.label}
              </DropdownMenuItem>
            ))
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      )}
      {canWriteUsers && (
        <Button size="sm" onClick={onCreateUser}>
          <Plus className="mr-1 h-4 w-4" />
          {t('admin.users.create.open')}
        </Button>
      )}
      {canWriteUsers && (
        <Button variant="outline" size="sm" onClick={onImport}>
          <Upload className="mr-1 h-4 w-4" />
          {t('admin.identity.import')}
        </Button>
      )}
      <AdminExportRefreshActions
        onExport={onExport}
        onRefresh={onRefresh}
        refreshing={refreshing}
      />
      <span className="text-sm text-muted-foreground">
        {loading
          ? t('common.loading')
          : t('admin.users.toolbar.totalUsers', { count: total })}
      </span>
    </div>
  )
}
