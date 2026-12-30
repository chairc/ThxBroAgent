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
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { KeyRound, Loader2, Search, ShieldCheck } from 'lucide-react'
import { toast } from 'sonner'
import { useI18n } from '@/i18n/provider'
import { adminApi } from '@/lib/api'
import type { AdminUser } from '@/lib/api/types'
import { deferTask } from '@/lib/ui/defer'

/** 权限弹窗模式 */
type PermissionMode = 'mcp' | 'a2a'

type UserPermissionDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  user: AdminUser | null
  /** 权限类型: mcp=仅MCP权限, a2a=仅A2A权限 */
  mode: PermissionMode
  /** 平台管理员仅可更新已授权服务的个人密钥，不可改变授权勾选 */
  keysOnly?: boolean
  onSuccess: () => void
}>

/** 服务列表项的渲染数据：key 为服务标识，platformName 为平台展示名 */
type PermissionServerOption = Readonly<{
  key: string
  platformName?: string | null
}>

/**
 * 权限弹窗说明文案
 *
 * Args:
 *   limited: 是否平台管理员仅密钥模式
 *   mode: 权限类型
 *   isPrivilegedUser: 目标用户是否为特权角色
 */
function PermissionDialogDescription({
  limited,
  mode,
  isPrivilegedUser,
}: {
  limited: boolean
  mode: PermissionMode
  isPrivilegedUser: boolean
}) {
  const { t } = useI18n()
  if (limited) {
    return <DialogDescription>{t('admin.users.perm.descKeysOnly')}</DialogDescription>
  }
  if (mode === 'mcp') {
    return (
      <DialogDescription>
        {t(isPrivilegedUser
          ? 'admin.users.perm.descMcpPrivileged'
          : 'admin.users.perm.descMcp')}
      </DialogDescription>
    )
  }
  return <DialogDescription>{t('admin.users.perm.descA2a')}</DialogDescription>
}

/**
 * 特权角色 A2A 无需配置提示
 *
 * Args:
 *   role: 目标用户平台角色
 */
function PermissionPrivilegedNotice({ role }: { role?: AdminUser['role'] }) {
  const { t } = useI18n()
  return (
    <div className="py-6 text-center text-sm text-muted-foreground">
      <ShieldCheck className="h-8 w-8 mx-auto mb-2 text-primary" />
      {t(role === 'super_admin'
        ? 'admin.users.perm.privilegedSuperAdmin'
        : 'admin.users.perm.privilegedAdmin')}
    </div>
  )
}

type PermissionServerItemProps = Readonly<{
  item: PermissionServerOption
  mode: PermissionMode
  limited: boolean
  isSelected: boolean
  isConfigured: boolean
  keyEdit?: string
  onToggle: () => void
  onKeyEdit: (value: string) => void
  onClearKey: () => void
}>

/**
 * 单个服务授权项（含 MCP 个人密钥面板）
 *
 * Args:
 *   item: 服务标识与平台展示名
 *   mode: 权限类型
 *   limited: 是否锁定授权勾选（仅密钥模式）
 *   isSelected: 当前是否已勾选
 *   isConfigured: 服务是否已配置个人密钥
 *   keyEdit: 该服务未提交的密钥编辑值，未编辑时为 undefined
 *   onToggle: 切换授权勾选
 *   onKeyEdit: 更新密钥编辑值
 *   onClearKey: 标记清除已配置密钥
 */
function PermissionServerItem({
  item,
  mode,
  limited,
  isSelected,
  isConfigured,
  keyEdit,
  onToggle,
  onKeyEdit,
  onClearKey,
}: PermissionServerItemProps) {
  const { t } = useI18n()
  const edited = keyEdit !== undefined
  return (
    <div>
      <div
        className={`flex items-center justify-between gap-3 p-2 rounded-md border transition-colors ${
          limited ? '' : 'cursor-pointer '
        }${
          isSelected ? 'bg-primary/5 border-primary/30' : 'hover:bg-muted/30'
        }`}
        onClick={limited ? undefined : onToggle}
      >
        <div className="min-w-0 flex-1">
          <span className="text-sm font-medium">{item.key}</span>
          {item.platformName && (
            <span className="text-xs text-muted-foreground ml-2">
              ({item.platformName})
            </span>
          )}
          {mode === 'mcp' && isSelected && (
            <span className={`text-xs ml-2 ${edited || isConfigured ? 'text-primary' : 'text-muted-foreground'}`}>
              {edited
                ? keyEdit
                  ? t('admin.users.perm.keyFilled')
                  : t('admin.users.perm.keyWillClear')
                : isConfigured
                  ? t('admin.users.perm.keyConfigured')
                  : t('admin.users.perm.keyNotConfigured')}
            </span>
          )}
        </div>
        <Switch
          checked={isSelected}
          onCheckedChange={onToggle}
          onClick={(e) => e.stopPropagation()}
          disabled={limited}
        />
      </div>
      {/* 密钥输入面板: 左侧主色强调条 + 浅底, 视觉上归属上方被选中的服务项 */}
      {mode === 'mcp' && isSelected && (
        <div
          className="mt-1.5 flex items-center gap-2 rounded-md border-l-2 border-primary/40 bg-muted/40 py-1.5 pl-2.5 pr-2"
          onClick={(e) => e.stopPropagation()}
        >
          <KeyRound className="size-3.5 flex-shrink-0 text-muted-foreground" />
          <Input
            type="password"
            className="h-7 text-xs"
            placeholder={limited
              ? t('admin.users.perm.keyPlaceholderScoped')
              : t('admin.users.perm.keyPlaceholder')}
            value={keyEdit ?? ''}
            onChange={(e) => onKeyEdit(e.target.value)}
          />
          {isConfigured && (
            <Button
              variant="ghost"
              size="sm"
              className="h-7 flex-shrink-0 cursor-pointer px-2 text-xs text-muted-foreground hover:text-destructive"
              onClick={onClearKey}
            >
              {t('admin.users.perm.clearKey')}
            </Button>
          )}
        </div>
      )}
    </div>
  )
}

type PermissionServerSelectorProps = Readonly<{
  mode: PermissionMode
  modeLabel: string
  limited: boolean
  query: string
  searchQuery: string
  onSearchQueryChange: (value: string) => void
  currentList: PermissionServerOption[]
  currentSelected: Set<string>
  totalCount: number
  apiKeysConfigured: Record<string, boolean>
  apiKeyEdits: Record<string, string>
  onSelectAll: (selectAll: boolean) => void
  onToggle: (key: string) => void
  onKeyEdit: (key: string, value: string) => void
  onClearKey: (key: string) => void
}>

/**
 * 服务授权选择区（搜索、全选与可滚动服务列表）
 *
 * Args:
 *   mode: 权限类型
 *   modeLabel: 当前模式展示名
 *   limited: 是否锁定授权勾选（仅密钥模式）
 *   query: 归一化后的搜索关键词
 *   searchQuery: 搜索框原始输入
 *   onSearchQueryChange: 搜索输入变化回调
 *   currentList: 当前过滤后的服务列表
 *   currentSelected: 当前已选服务标识集合
 *   totalCount: 当前模式下全部服务数量
 *   apiKeysConfigured: 各服务是否已配置个人密钥
 *   apiKeyEdits: 各服务未提交的密钥编辑值
 *   onSelectAll: 全选或取消全选当前过滤结果
 *   onToggle: 切换单个服务授权
 *   onKeyEdit: 更新单个服务密钥编辑值
 *   onClearKey: 标记清除单个服务已配置密钥
 */
function PermissionServerSelector({
  mode,
  modeLabel,
  limited,
  query,
  searchQuery,
  onSearchQueryChange,
  currentList,
  currentSelected,
  totalCount,
  apiKeysConfigured,
  apiKeyEdits,
  onSelectAll,
  onToggle,
  onKeyEdit,
  onClearKey,
}: PermissionServerSelectorProps) {
  const { t } = useI18n()
  return (
    <div className="space-y-2">
      {/* 搜索框 + 全选/取消全选(仅密钥模式隐藏——授权不可改) */}
      <div className="flex items-center gap-2">
        <div className="relative flex-1">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder={t('admin.users.perm.searchPlaceholder', { mode: modeLabel })}
            value={searchQuery}
            onChange={(e) => onSearchQueryChange(e.target.value)}
            className="pl-8 h-8 text-sm"
          />
        </div>
        {!limited && (
          <>
            <Button
              variant="outline"
              size="sm"
              className="h-8 cursor-pointer text-xs flex-shrink-0"
              onClick={() => onSelectAll(true)}
              disabled={currentList.length === 0}
            >
              {t('admin.users.perm.selectAll')}
            </Button>
            <Button
              variant="outline"
              size="sm"
              className="h-8 cursor-pointer text-xs flex-shrink-0"
              onClick={() => onSelectAll(false)}
              disabled={currentList.length === 0}
            >
              {t('admin.users.perm.clear')}
            </Button>
          </>
        )}
      </div>
      {/* 已选统计(仅密钥模式提示密钥语义) */}
      <div className="flex items-center justify-between text-xs text-muted-foreground">
        <span>
          {limited
            ? t('admin.users.perm.keysOnlyHint')
            : `${t('admin.users.perm.selected', {
                selected: currentSelected.size,
                total: totalCount,
              })}${query ? t('admin.users.perm.filtered', { count: currentList.length }) : ''}`}
        </span>
      </div>
      {/* 服务列表(可滚动) */}
      <div className="space-y-1 max-h-[350px] overflow-y-auto">
        {currentList.length === 0 ? (
          <p className="text-xs text-muted-foreground py-4 text-center">
            {t('admin.users.perm.noMatch', { mode: modeLabel })}
          </p>
        ) : (
          currentList.map((item) => (
            <PermissionServerItem
              key={item.key}
              item={item}
              mode={mode}
              limited={limited}
              isSelected={currentSelected.has(item.key)}
              isConfigured={apiKeysConfigured[item.key] === true}
              keyEdit={apiKeyEdits[item.key]}
              onToggle={() => onToggle(item.key)}
              onKeyEdit={(value) => onKeyEdit(item.key, value)}
              onClearKey={() => onClearKey(item.key)}
            />
          ))
        )}
      </div>
    </div>
  )
}

type PermissionDialogBodyProps = Readonly<{
  loading: boolean
  mode: PermissionMode
  modeLabel: string
  limited: boolean
  query: string
  searchQuery: string
  onSearchQueryChange: (value: string) => void
  currentList: PermissionServerOption[]
  currentSelected: Set<string>
  totalCount: number
  apiKeysConfigured: Record<string, boolean>
  apiKeyEdits: Record<string, string>
  onSelectAll: (selectAll: boolean) => void
  onToggle: (key: string) => void
  onKeyEdit: (key: string, value: string) => void
  onClearKey: (key: string) => void
}>

/**
 * 权限弹窗主体：按加载态、可分配数量与选择区分支渲染
 *
 * Args:
 *   loading: 是否正在加载服务与权限
 *   mode: 权限类型
 *   modeLabel: 当前模式展示名
 *   limited: 是否锁定授权勾选（仅密钥模式）
 *   query: 归一化后的搜索关键词
 *   searchQuery: 搜索框原始输入
 *   onSearchQueryChange: 搜索输入变化回调
 *   currentList: 当前过滤后的服务列表
 *   currentSelected: 当前已选服务标识集合
 *   totalCount: 当前模式下全部服务数量
 *   apiKeysConfigured: 各服务是否已配置个人密钥
 *   apiKeyEdits: 各服务未提交的密钥编辑值
 *   onSelectAll: 全选或取消全选当前过滤结果
 *   onToggle: 切换单个服务授权
 *   onKeyEdit: 更新单个服务密钥编辑值
 *   onClearKey: 标记清除单个服务已配置密钥
 */
function PermissionDialogBody({
  loading,
  mode,
  modeLabel,
  limited,
  query,
  searchQuery,
  onSearchQueryChange,
  currentList,
  currentSelected,
  totalCount,
  apiKeysConfigured,
  apiKeyEdits,
  onSelectAll,
  onToggle,
  onKeyEdit,
  onClearKey,
}: PermissionDialogBodyProps) {
  const { t } = useI18n()
  if (loading) {
    return (
      <div className="py-8 text-center text-sm text-muted-foreground">
        <Loader2 className="h-5 w-5 mx-auto mb-2 animate-spin" />
        {t('common.loading')}
      </div>
    )
  }
  if (totalCount === 0) {
    return (
      <div className="py-6 text-center text-sm text-muted-foreground">
        {t('admin.users.perm.noAssignable', { mode: modeLabel })}
      </div>
    )
  }
  return (
    <PermissionServerSelector
      mode={mode}
      modeLabel={modeLabel}
      limited={limited}
      query={query}
      searchQuery={searchQuery}
      onSearchQueryChange={onSearchQueryChange}
      currentList={currentList}
      currentSelected={currentSelected}
      totalCount={totalCount}
      apiKeysConfigured={apiKeysConfigured}
      apiKeyEdits={apiKeyEdits}
      onSelectAll={onSelectAll}
      onToggle={onToggle}
      onKeyEdit={onKeyEdit}
      onClearKey={onClearKey}
    />
  )
}

/**
 * 用户级权限绑定弹窗
 *
 * 以用户为中心,展示并编辑该用户已授权的平台MCP或A2A服务列表。
 * mode='mcp': 仅加载/展示/保存MCP权限
 * mode='a2a': 仅加载/展示/保存A2A权限
 * - 通过开关勾选,提交时全量覆盖
 * - 超管/管理员默认拥有全部权限,提示无需配置
 * - keysOnly模式(平台管理员): 授权勾选锁定为当前状态,仅可更新已授权服务的个人密钥
 */
export function UserPermissionDialog({
  open,
  onOpenChange,
  user,
  mode,
  keysOnly,
  onSuccess,
}: UserPermissionDialogProps) {
  const { t } = useI18n()
  const [mcpServers, setMcpServers] = useState<{ server_name: string; platform_name?: string | null }[]>([])
  const [a2aServers, setA2aServers] = useState<{ id: string; platform_name?: string | null }[]>([])
  const [selectedMcp, setSelectedMcp] = useState<Set<string>>(new Set())
  const [selectedA2a, setSelectedA2a] = useState<Set<string>>(new Set())
  /** 各MCP服务个人密钥配置状态(仅是否已配置,明文不回显) */
  const [apiKeysConfigured, setApiKeysConfigured] = useState<Record<string, boolean>>({})
  /** 个人密钥脏编辑(仅提交被修改的服务: 非空=设置,空串=清除) */
  const [apiKeyEdits, setApiKeyEdits] = useState<Record<string, string>>({})
  const [loading, setLoading] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')

  /** A2A短路: 特权角色运行时默认全量A2A,无需配置;MCP不短路(特权角色同样需配置个人密钥) */
  const isPrivileged = mode === 'a2a' && (user?.role === 'super_admin' || user?.role === 'admin')
  /** 特权角色提示: MCP授权仅用于密钥注入管理,运行时工具不受限 */
  const isPrivilegedUser = user?.role === 'super_admin' || user?.role === 'admin'
  /** 仅密钥模式: 平台管理员不可改变授权勾选 */
  const limited = mode === 'mcp' && !!keysOnly
  const modeLabel = mode === 'mcp'
    ? (limited ? t('admin.users.perm.modePlatformKey') : 'MCP')
    : 'A2A'

  const loadData = useCallback(async () => {
    if (!user) return
    setLoading(true)
    setSearchQuery('')
    try {
      if (mode === 'mcp') {
        // 仅加载MCP服务列表和用户MCP权限
        const [mcpData, mcpPerm] = await Promise.all([
          adminApi.listMCPServers(),
          adminApi.getUserMcpPermissions(user.user_id),
        ])
        setMcpServers(
          (mcpData.mcp_servers || [])
            .filter((s) => s.category === 'platform')
            .map((s) => ({ server_name: s.server_name, platform_name: s.platform_name }))
        )
        setSelectedMcp(new Set(mcpPerm.mcp_server_names || []))
        setApiKeysConfigured(mcpPerm.api_keys_configured || {})
        setApiKeyEdits({})
      } else {
        // 仅加载A2A服务列表和用户A2A权限
        const [a2aData, a2aPerm] = await Promise.all([
          adminApi.listA2AServers(),
          adminApi.getUserA2aPermissions(user.user_id),
        ])
        setA2aServers(
          (a2aData.a2a_servers || [])
            .filter((s) => s.category === 'platform')
            .map((s) => ({ id: s.id, platform_name: s.platform_name }))
        )
        setSelectedA2a(new Set(a2aPerm.a2a_server_ids || []))
      }
    } catch {
      toast.error(t('admin.users.perm.loadFailed', { mode: modeLabel }))
    } finally {
      setLoading(false)
    }
  }, [user, mode, modeLabel, t])

  useEffect(() => {
    if (open && user) {
      deferTask(loadData)
    }
  }, [open, user, loadData])

  const handleToggleMcp = (name: string) => {
    setSelectedMcp((prev) => {
      const next = new Set(prev)
      if (next.has(name)) {
        next.delete(name)
        // 取消勾选同步丢弃该服务的未提交密钥编辑(未授权服务不能残留凭证)
        setApiKeyEdits((edits) => {
          if (!(name in edits)) return edits
          const nextEdits = { ...edits }
          delete nextEdits[name]
          return nextEdits
        })
      } else {
        next.add(name)
      }
      return next
    })
  }

  const handleToggleA2a = (id: string) => {
    setSelectedA2a((prev) => {
      const next = new Set(prev)
      if (next.has(id)) {
        next.delete(id)
      } else {
        next.add(id)
      }
      return next
    })
  }

  /** 按当前模式切换 MCP 或 A2A 服务授权 */
  const handleToggle = (key: string) => {
    if (mode === 'mcp') {
      handleToggleMcp(key)
    } else {
      handleToggleA2a(key)
    }
  }

  /** 全选/取消全选(仅对当前过滤结果操作) */
  const handleSelectAll = (selectAll: boolean) => {
    if (mode === 'mcp') {
      setSelectedMcp((prev) => {
        const next = new Set(prev)
        for (const s of filteredMcpServers) {
          if (selectAll) {
            next.add(s.server_name)
          } else {
            next.delete(s.server_name)
          }
        }
        return next
      })
    } else {
      setSelectedA2a((prev) => {
        const next = new Set(prev)
        for (const s of filteredA2aServers) {
          if (selectAll) {
            next.add(s.id)
          } else {
            next.delete(s.id)
          }
        }
        return next
      })
    }
  }

  /** 更新单个服务的未提交密钥编辑值 */
  const handleKeyEdit = (key: string, value: string) => {
    setApiKeyEdits((prev) => ({ ...prev, [key]: value }))
  }

  /** 标记清除单个已配置的个人密钥 */
  const handleClearKey = (key: string) => {
    setApiKeyEdits((prev) => ({ ...prev, [key]: '' }))
  }

  const handleSubmit = async () => {
    if (!user) return
    setSubmitting(true)
    try {
      if (mode === 'mcp') {
        // 个人密钥仅提交被修改的服务(非空=设置,空串=清除,未触碰=保持)
        await adminApi.setUserMcpPermissions(user.user_id, Array.from(selectedMcp), apiKeyEdits)
      } else {
        await adminApi.setUserA2aPermissions(user.user_id, Array.from(selectedA2a))
      }
      toast.success(t('admin.users.perm.updated', { name: user.username, mode: modeLabel }))
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.users.perm.saveFailed'))
    } finally {
      setSubmitting(false)
    }
  }

  // 搜索过滤
  const query = searchQuery.trim().toLowerCase()
  const filteredMcpServers = query
    ? mcpServers.filter((s) =>
        s.server_name.toLowerCase().includes(query) ||
        (s.platform_name || '').toLowerCase().includes(query)
      )
    : mcpServers
  const filteredA2aServers = query
    ? a2aServers.filter((s) =>
        s.id.toLowerCase().includes(query) ||
        (s.platform_name || '').toLowerCase().includes(query)
      )
    : a2aServers

  const currentList: PermissionServerOption[] = mode === 'mcp'
    ? filteredMcpServers.map((s) => ({ key: s.server_name, platformName: s.platform_name }))
    : filteredA2aServers.map((s) => ({ key: s.id, platformName: s.platform_name }))
  const currentSelected = mode === 'mcp' ? selectedMcp : selectedA2a
  const allList = mode === 'mcp' ? mcpServers : a2aServers

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t('admin.users.perm.title', { mode: modeLabel, name: user?.username || '' })}</DialogTitle>
          <PermissionDialogDescription
            limited={limited}
            mode={mode}
            isPrivilegedUser={isPrivilegedUser}
          />
        </DialogHeader>

        {isPrivileged ? (
          <PermissionPrivilegedNotice role={user?.role} />
        ) : (
          <PermissionDialogBody
            loading={loading}
            mode={mode}
            modeLabel={modeLabel}
            limited={limited}
            query={query}
            searchQuery={searchQuery}
            onSearchQueryChange={setSearchQuery}
            currentList={currentList}
            currentSelected={currentSelected}
            totalCount={allList.length}
            apiKeysConfigured={apiKeysConfigured}
            apiKeyEdits={apiKeyEdits}
            onSelectAll={handleSelectAll}
            onToggle={handleToggle}
            onKeyEdit={handleKeyEdit}
            onClearKey={handleClearKey}
          />
        )}

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={submitting}>
            {t('common.cancel')}
          </Button>
          <Button onClick={handleSubmit} disabled={submitting || loading || isPrivileged}>
            {submitting ? t('admin.users.saving') : t('common.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
