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

import { useState, useCallback, useEffect, useRef, useMemo, type CSSProperties } from 'react'
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import { Input } from '@/components/ui/input'
import { DataPagination } from '@/components/ui/data-pagination'
import { Label } from '@/components/ui/label'
import { Badge } from '@/components/ui/badge'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { toast } from 'sonner'
import {
  Ban,
  Trash2,
  Search,
  Shield,
  ShieldCheck,
  User as UserIcon,
  Loader2,
  Pencil,
  MessageSquare,
  ChevronDown,
  KeyRound,
  FileText,
  Plus,
  Download,
  Eye,
  Upload,
  UserCheck,
  UserX,
} from 'lucide-react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from '@/components/ui/dialog'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { ChatMessage } from '@/components/chat/chat-message'
import { PlanPanel } from '@/components/chat/plan-panel'
import { ReplayViewPanel } from '@/components/admin/replay-view-panel'
import { FilePreviewPanel } from '@/components/preview/file-preview-panel'
import { EmbeddedVNC } from '@/components/vnc/embedded-vnc'
import { useSessionDetail } from '@/hooks/use-session-detail'
import { useUiFeatures } from '@/hooks/use-ui-features'
import {
  eventsToTimeline,
  getLatestPlanFromEvents,
  sessionFileToAttachment,
  type AttachmentFile,
} from '@/lib/session/session-events'
import { cn, formatFileSize } from '@/lib/utils'
import { planNameKey } from '@/lib/plan-labels'
import { isPlanExemptRole } from '@/lib/plan-exemption'
import { adminApi } from '@/lib/api'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type { AdminUser, UserRole, PaginationMeta, AdminMCPServer, AdminA2AServer, UpdateUserProfileParams, Session, SessionFile, AdminAssetImpact, AdminPendingDeletionUser } from '@/lib/api/types'
import { deferTask } from '@/lib/ui/defer'
import { runSequential } from '@/lib/utils/batch'
import { downloadCsv, serializeCsv } from '@/lib/identity/csv'
import { useRowSelection } from '@/hooks/use-row-selection'
import { useRefresh } from '@/hooks/use-refresh'
import { BatchActionBar } from './batch-action-bar'
import { CsvImportDialog } from './csv-import-dialog'
import { PermissionGate } from './permission-gate'
import { UserDetailDialog } from './user-detail-dialog'
import { platformRoleName } from './role-label'

/** 删除前预检是否存在需要提示的自建资产 */
function hasDeleteImpact(impact: AdminAssetImpact): boolean {
  return Boolean(
    impact.bots.total
    || impact.mcp_servers
    || impact.a2a_servers
    || impact.skills_personal
    || impact.inbound_clients.total,
  )
}

/** MCP/A2A筛选下拉选项 */

const ROLE_LABEL_KEYS: Record<UserRole, MessageKey> = {
  super_admin: 'admin.users.role.superAdmin',
  admin: 'admin.users.role.admin',
  user: 'admin.users.role.user',
}

const ROLE_FILTER_OPTIONS: { value: UserRole | 'all'; labelKey: MessageKey }[] = [
  { value: 'all', labelKey: 'admin.users.roleFilter.all' },
  { value: 'super_admin', labelKey: 'admin.users.role.superAdmin' },
  { value: 'admin', labelKey: 'admin.users.role.admin' },
  { value: 'user', labelKey: 'admin.users.role.user' },
]

/**
 * 可分配角色选项(仅超管可操作)
 *
 * super_admin 为受保护角色不可分配,故仅提供 admin/user。
 */
const ASSIGNABLE_ROLE_OPTIONS: { value: UserRole; labelKey: MessageKey }[] = [
  { value: 'admin', labelKey: 'admin.users.role.admin' },
  { value: 'user', labelKey: 'admin.users.role.user' },
]

/** 默认每页数量 */
const DEFAULT_PAGE_SIZE = 20

/** 解析用户套餐展示名（内置计划本地化，缺失回退计划标识） */
function resolveUserPlanLabel(
  user: Pick<AdminUser, 'plan_name' | 'plan_key'>,
  t: (key: MessageKey) => string,
): string | null {
  if (!user.plan_name && !user.plan_key) return null
  const nameKey = user.plan_name ? planNameKey(user.plan_name) : null
  return nameKey ? t(nameKey) : (user.plan_name ?? user.plan_key ?? null)
}

/**
 * 用户管理视图
 *
 * 表格形式展示用户列表(全量服务端分页+筛选),支持:
 * - 角色筛选(服务端)
 * - 用户名/手机号/显示名搜索(服务端,300ms防抖)
 * - MCP/A2A服务筛选(服务端,仅展示已授权该服务的用户)
 * - 角色编辑(需 `admin.users.write`;超管账户受保护不可修改)
 * - 启用/禁用切换(超管账户不可禁用;当前登录账户不可禁用自己)
 * - 删除用户(需 `admin.users.write`;超管账户不可删除)
 * - 查看MCP/A2A授权数量,点击MCP列仅配置MCP权限,点击A2A列仅配置A2A权限
 * - 查看用户全部会话(需 `admin.users.read`,只读列表: 状态/最新消息/未读/自动化标识)
 */
export function UserManagement({ mcpServers, a2aServers }: { mcpServers: AdminMCPServer[]; a2aServers: AdminA2AServer[] }) {
  const { t, locale } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const features = useUiFeatures()
  /** 平台角色显示名（角色表可改名，用户列表随之更新） */
  const [platformRoleNames, setPlatformRoleNames] = useState<Record<string, string>>({})
  /** 当前登录用户: 用于超管专属区块与「不能操作自己」校验 */
  const { user: currentUser, isSuperAdmin, can } = useAuth()
  /** 用户查看、增删改与筛选均按动作码判定（超管的 `can()` 恒真） */
  const canWriteUsers = can('admin.users.write')
  const canReadUsers = can('admin.users.read')
  const canReadRoles = can('admin.roles.read')
  /** 平台管理员视角: 仅维护个人密钥与受保护的平台角色扩展 */
  const isPlatformAdmin = currentUser?.role === 'admin'
  const [users, setUsers] = useState<AdminUser[]>([])
  const [loading, setLoading] = useState(true)
  const [roleFilter, setRoleFilter] = useState<UserRole | 'all'>('all')
  /** 搜索输入(即时更新,用于受控输入框) */
  const [searchInput, setSearchInput] = useState('')
  /** 搜索查询(防抖后的值,用于API请求) */
  const [searchQuery, setSearchQuery] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE)
  const [pagination, setPagination] = useState<PaginationMeta | null>(null)
  /** MCP/A2A服务端筛选(影响API查询) */
  const [mcpFilter, setMcpFilter] = useState('')
  const [a2aFilter, setA2aFilter] = useState('')
  const [permDialog, setPermDialog] = useState<{
    open: boolean
    user: AdminUser | null
    mode: 'mcp' | 'a2a'
  }>({
    open: false,
    user: null,
    mode: 'mcp',
  })
  /** 删除确认弹窗目标(非null时显示弹窗) */
  const [deleteTarget, setDeleteTarget] = useState<AdminUser | null>(null)
  const [deleting, setDeleting] = useState(false)
  /** 删除前资产影响面(加载完成后在弹窗内展示清单) */
  const [deleteImpact, setDeleteImpact] = useState<AdminAssetImpact | null>(null)
  /** 删除放行位: 公开Bot(需超管显式确认) */
  const [deleteForcePublic, setDeleteForcePublic] = useState(false)
  /** 删除放行位: 吊销近30天活跃入站凭证 */
  const [deleteRevokeInbound, setDeleteRevokeInbound] = useState(false)
  /** 删除处置: 归档并转交全部资产(资源级处置, 覆盖上面两个放行位) */
  const [deleteArchiveAssets, setDeleteArchiveAssets] = useState(false)
  /** 编辑用户基本信息弹窗目标(非null时显示弹窗) */
  const [editTarget, setEditTarget] = useState<AdminUser | null>(null)
  /** 查看用户会话弹窗目标(非null时显示弹窗) */
  const [sessionsTarget, setSessionsTarget] = useState<AdminUser | null>(null)
  const [createUserOpen, setCreateUserOpen] = useState(false)
  /** 待注销账户(仅超管可见, 脱敏列表) */
  const [pendingDeletions, setPendingDeletions] = useState<AdminPendingDeletionUser[]>([])
  const [pendingDeletionsState, setPendingDeletionsState] = useState<'loading' | 'ready' | 'error'>('loading')
  const [cancelDeletionTarget, setCancelDeletionTarget] = useState<AdminPendingDeletionUser | null>(null)
  const [cancellingDeletion, setCancellingDeletion] = useState(false)
  /** 详情弹窗目标(有效权限/权益只读预览) */
  const [detailTarget, setDetailTarget] = useState<AdminUser | null>(null)
  /** 批量启停: 目标状态(null=未打开确认弹窗) */
  const [batchStatusTarget, setBatchStatusTarget] = useState<boolean | null>(null)
  const [batchStatusRunning, setBatchStatusRunning] = useState(false)
  /** 导入会话内的用户名去重集合 */
  const importNamesRef = useRef<Set<string>>(new Set())
  const [importOpen, setImportOpen] = useState(false)
  /** 表格多选 */
  const selection = useRowSelection()

  /** 当前筛选条件引用(供操作后刷新使用,避免状态闭包过期) */
  const filtersRef = useRef({ mcpFilter, a2aFilter, roleFilter, searchQuery })
  useEffect(() => {
    filtersRef.current = { mcpFilter, a2aFilter, roleFilter, searchQuery }
  })
  /** 用户列表请求序号(竞态守卫: 筛选/防抖/翻页并发时仅最新请求可落地) */
  const fetchSeqRef = useRef(0)

  const fetchUsers = useCallback(async (
    targetPage: number,
    mcp?: string,
    a2a?: string,
    role?: string,
    search?: string,
  ) => {
    if (!canReadUsers) {
      setLoading(false)
      return
    }
    const seq = ++fetchSeqRef.current
    try {
      setLoading(true)
      const data = await adminApi.listUsers({
        page: targetPage,
        page_size: pageSize,
        mcp_server: mcp || undefined,
        a2a_server: a2a || undefined,
        role: role || undefined,
        search: search || undefined,
      })
      if (seq !== fetchSeqRef.current) return // 过期响应丢弃(已有更新的请求在途/落地)
      setUsers(data.users || [])
      setPagination(data.pagination || null)
    } catch {
      if (seq === fetchSeqRef.current) toast.error(t('admin.users.toast.loadFailed'))
    } finally {
      if (seq === fetchSeqRef.current) setLoading(false)
    }
  }, [canReadUsers, pageSize, t])

  /** 待注销账户列表(仅超管接口, 失败只影响本区块) */
  const loadPendingDeletions = useCallback(async () => {
    setPendingDeletionsState('loading')
    try {
      const data = await adminApi.listPendingDeletions()
      setPendingDeletions(data.users ?? [])
      setPendingDeletionsState('ready')
    } catch {
      setPendingDeletionsState('error')
    }
  }, [])

  useEffect(() => {
    if (!isSuperAdmin) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 超管进入页面时拉取待注销列表
    void loadPendingDeletions()
  }, [isSuperAdmin, loadPendingDeletions])

  // 角色显示名来自角色表（平台角色可改名），用户列表随之更新
  useEffect(() => {
    if (!canReadRoles) {
      setPlatformRoleNames({})
      return
    }
    adminApi.listRoles(null, 'platform')
      .then((data) => setPlatformRoleNames(
        Object.fromEntries(data.roles.map((role) => [role.key, role.name])),
      ))
      .catch(() => setPlatformRoleNames({}))
  }, [canReadRoles])

  /** 角色展示名：优先角色表名称（默认英文名按语言本地化），缺失时回退内置文案 */
  const roleLabel = useCallback((role: UserRole) => {
    const stored = platformRoleNames[role]
    return stored ? platformRoleName(t, role, stored) : t(ROLE_LABEL_KEYS[role])
  }, [platformRoleNames, t])

  // MCP/A2A筛选下拉选项由父组件传入的服务列表派生(仅展示平台类服务)
  const mcpOptions = useMemo(() =>
    mcpServers.filter(s => s.category === 'platform').map(s => ({ value: s.server_name, label: s.platform_name || s.server_name }))
  , [mcpServers])
  const a2aOptions = useMemo(() =>
    a2aServers.filter(s => s.category === 'platform').map(s => ({ value: s.id, label: s.platform_name || s.id }))
  , [a2aServers])

  // 搜索输入防抖(300ms后同步到searchQuery,触发服务端查询)
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearchQuery(searchInput.trim())
    }, 300)
    return () => clearTimeout(timer)
  }, [searchInput])

  // 筛选条件变化时重置到第1页并重新加载(全量服务端筛选)
  useEffect(() => {
    if (!canReadUsers) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 无查看权限时结束加载态
      setLoading(false)
      return
    }
    const role = roleFilter === 'all' ? undefined : roleFilter
    selection.clear()
    setPage(1)
    deferTask(() => fetchUsers(1, mcpFilter, a2aFilter, role, searchQuery || undefined))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mcpFilter, a2aFilter, roleFilter, searchQuery, pageSize, canReadUsers])

  /** 使用当前筛选条件刷新当前页(供增删改操作后调用) */
  const refreshCurrentPage = useCallback(() => {
    const f = filtersRef.current
    const role = f.roleFilter === 'all' ? undefined : f.roleFilter
    fetchUsers(page, f.mcpFilter, f.a2aFilter, role, f.searchQuery || undefined)
  }, [page, fetchUsers])

  /** 通用刷新：动效开启时展示毛玻璃遮罩与最短展示时长 */
  const refreshAction = useCallback(async () => {
    const f = filtersRef.current
    const role = f.roleFilter === 'all' ? undefined : f.roleFilter
    await fetchUsers(page, f.mcpFilter, f.a2aFilter, role, f.searchQuery || undefined)
  }, [page, fetchUsers])
  const { refreshing, refresh } = useRefresh(refreshAction)

  const handlePageChange = (newPage: number) => {
    if (loading) return
    const totalPages = pagination?.total_pages ?? 1
    if (newPage < 1 || newPage > totalPages) return
    setPage(newPage)
    selection.clear()
    const f = filtersRef.current
    const role = f.roleFilter === 'all' ? undefined : f.roleFilter
    fetchUsers(newPage, f.mcpFilter, f.a2aFilter, role, f.searchQuery || undefined)
  }

  const handleUpdateRole = async (user: AdminUser, role: UserRole) => {
    if (user.role === role) return
    try {
      await adminApi.updateUserRole(user.user_id, role)
      toast.success(
        t('admin.users.toast.roleSet', { name: user.username, role: roleLabel(role) }),
      )
      refreshCurrentPage()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.users.toast.roleUpdateFailed'))
    }
  }

  const handleToggleStatus = async (user: AdminUser) => {
    try {
      await adminApi.updateUserStatus(user.user_id, !user.is_active)
      toast.success(t(
        user.is_active ? 'admin.users.toast.userDisabled' : 'admin.users.toast.userEnabled',
        { name: user.username },
      ))
      refreshCurrentPage()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.users.toast.actionFailed'))
    }
  }

  /** 点击删除按钮,打开确认弹窗并预检资产影响面 */
  const handleDeleteClick = (user: AdminUser) => {
    setDeleteTarget(user)
    setDeleteImpact(null)
    // 每次打开重置放行位, 避免沿用上一次的勾选
    setDeleteForcePublic(false)
    setDeleteRevokeInbound(false)
    setDeleteArchiveAssets(false)
    void (async () => {
      try {
        setDeleteImpact(await adminApi.getUserAssetImpact(user.user_id))
      } catch {
        // 预检失败不阻断删除流程,后端仍会做硬阻断并返回可读原因
      }
    })()
  }

  /** 确认删除(弹窗确认按钮) */
  const handleDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      // 弹窗内已展示影响面, 显式回填目标用户ID作为确认位; 放行位按勾选结果传递
      const result = await adminApi.deleteUser(deleteTarget.user_id, {
        confirmUserId: deleteTarget.user_id,
        archiveAssets: deleteArchiveAssets,
        forcePublic: !deleteArchiveAssets && deleteForcePublic,
        revokeInbound: !deleteArchiveAssets && deleteRevokeInbound,
      })
      const disposed = [
        result.bots_archived_transferred > 0
          && t('admin.users.delete.botsArchived', { count: result.bots_archived_transferred }),
        result.mcp_servers_disabled_transferred > 0
          && t('admin.users.delete.mcpTransferred', { count: result.mcp_servers_disabled_transferred }),
        result.a2a_servers_disabled_transferred > 0
          && t('admin.users.delete.a2aTransferred', { count: result.a2a_servers_disabled_transferred }),
        result.skills_archived > 0
          && t('admin.users.delete.skillsArchived', { count: result.skills_archived }),
        result.inbound_clients_revoked > 0
          && t('admin.users.delete.inboundRevoked', { count: result.inbound_clients_revoked }),
      ].filter(Boolean)
      toast.success(disposed.length > 0
        ? t('admin.users.delete.successWithDisposition', {
            items: disposed.join(t('admin.users.delete.dispositionSeparator')),
          })
        : t('admin.users.delete.success'))
      // 删除后若当前页已空,回退到上一页
      if (users.length === 1 && page > 1) {
        const newPage = page - 1
        setPage(newPage)
        const f = filtersRef.current
        const role = f.roleFilter === 'all' ? undefined : f.roleFilter
        fetchUsers(newPage, f.mcpFilter, f.a2aFilter, role, f.searchQuery || undefined)
      } else {
        refreshCurrentPage()
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.users.delete.failed'))
    } finally {
      setDeleting(false)
      setDeleteTarget(null)
    }
  }

  /** 超管撤销待注销账户的注销请求(恢复启用, 不恢复已下架资产) */
  const handleCancelDeletion = async () => {
    if (!cancelDeletionTarget) return
    setCancellingDeletion(true)
    try {
      await adminApi.cancelPendingDeletion(cancelDeletionTarget.user_id)
      toast.success(t('admin.users.pendingDeletion.cancelSuccess'))
      setCancelDeletionTarget(null)
      await loadPendingDeletions()
      refreshCurrentPage()
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : t('admin.users.pendingDeletion.cancelFailed')
      )
    } finally {
      setCancellingDeletion(false)
    }
  }

  const handlePermissionSaved = () => {
    refreshCurrentPage()
  }

  /** 导出当前页用户为 CSV（角色/状态按当前语言） */
  const handleExport = () => {
    if (users.length === 0) {
      toast.error(t('admin.identity.export.empty'))
      return
    }
    downloadCsv(
      `users-page-${page}.csv`,
      serializeCsv([
        [
          t('admin.identity.users.csvUsername'),
          t('admin.identity.users.csvEmail'),
          t('admin.identity.users.csvPhone'),
          t('admin.identity.users.csvRole'),
          t('admin.identity.users.csvStatus'),
          t('admin.identity.users.csvCreatedAt'),
        ],
        ...users.map((user) => [
          user.username,
          user.email ?? '',
          user.phone,
          roleLabel(user.role),
          user.is_active
            ? t('admin.users.status.enabled')
            : t('admin.users.status.disabled'),
          user.created_at ?? '',
        ]),
      ]),
    )
    toast.success(t('admin.identity.export.done', { count: users.length }))
  }

  /** 批量启用/禁用（二次确认后逐个提交，汇总结果） */
  const handleBatchStatus = async () => {
    const targetActive = batchStatusTarget
    if (targetActive === null) return
    const targets = users.filter(
      (user) => selection.selected.has(user.user_id) && user.is_active !== targetActive,
    )
    setBatchStatusTarget(null)
    if (targets.length === 0) {
      toast.error(t('admin.identity.users.batchNoChange'))
      return
    }
    setBatchStatusRunning(true)
    const result = await runSequential(targets, (user) => (
      adminApi.updateUserStatus(user.user_id, targetActive)
    ))
    setBatchStatusRunning(false)
    selection.clear()
    refreshCurrentPage()
    if (result.failed.length === 0) {
      toast.success(t('admin.identity.users.batchDone', { ok: result.succeeded.length }))
    } else {
      toast.error(t('admin.identity.users.batchPartial', {
        ok: result.succeeded.length,
        failed: result.failed.length,
      }))
    }
  }

  /** 点击编辑按钮,打开编辑弹窗 */
  const handleEditClick = (user: AdminUser) => {
    setEditTarget(user)
  }

  /** 编辑成功后刷新列表 */
  const handleProfileUpdated = () => {
    refreshCurrentPage()
  }

  /** 点击查看会话按钮,打开会话列表弹窗 */
  const handleSessionsClick = (user: AdminUser) => {
    setSessionsTarget(user)
  }

  const renderRoleBadge = (role: UserRole) => {
    if (role === 'super_admin') {
      return (
        <Badge variant="default" className="bg-primary/10 text-primary border-primary/20">
          <ShieldCheck className="h-3 w-3 mr-1" />
          {roleLabel(role)}
        </Badge>
      )
    }
    if (role === 'admin') {
      return (
        <Badge variant="secondary" className="bg-info-50 dark:bg-info-950/40 text-info-700 dark:text-info-300 border-info-200 dark:border-info-800">
          <Shield className="h-3 w-3 mr-1" />
          {roleLabel(role)}
        </Badge>
      )
    }
    return (
      <Badge variant="outline">
        <UserIcon className="h-3 w-3 mr-1" />
        {roleLabel(role)}
      </Badge>
    )
  }

  const total = pagination?.total ?? 0

  /** 用户列表滚动容器: 仅表格区域滚动, 分页固定在底部 */
  const listScrollRef = useRef<HTMLDivElement>(null)

  // 切换页码后回到列表顶部, 避免停在上页的滚动位置
  useEffect(() => {
    listScrollRef.current?.scrollTo({ top: 0 })
  }, [page])

  if (!canReadUsers) {
    return (
      <div className="flex h-full min-h-0 flex-col gap-3">
        <p className="py-10 text-center text-sm text-muted-foreground">
          {t('admin.users.noReadPermission')}
        </p>
      </div>
    )
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      {/* 工具栏: 搜索 + 角色筛选 + MCP/A2A筛选 */}
      <div className="flex shrink-0 items-center gap-3 flex-wrap">
        <div className="relative flex-1 min-w-[200px] max-w-xs">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder={t('admin.users.toolbar.searchPlaceholder')}
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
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
                onClick={() => setRoleFilter(opt.value)}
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
              onClick={() => setMcpFilter('')}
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
                  onClick={() => setMcpFilter(opt.value)}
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
              onClick={() => setA2aFilter('')}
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
                  onClick={() => setA2aFilter(opt.value)}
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
          <Button size="sm" onClick={() => setCreateUserOpen(true)}>
            <Plus className="mr-1 h-4 w-4" />
            {t('admin.users.create.open')}
          </Button>
        )}
        {canWriteUsers && (
          <Button variant="outline" size="sm" onClick={() => {
            importNamesRef.current = new Set()
            setImportOpen(true)
          }}>
            <Upload className="mr-1 h-4 w-4" />
            {t('admin.identity.import')}
          </Button>
        )}
        <Button
          variant="outline"
          size="sm"
          onClick={handleExport}
          title={t('admin.identity.export.currentPage')}
          aria-label={t('admin.identity.export.currentPage')}
        >
          <Download className="mr-1 h-4 w-4" />
          {t('admin.identity.export')}
        </Button>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void refresh()}
          disabled={refreshing}
        >
          <RefreshIcon spinning={refreshing} className="mr-1 h-4 w-4" />
          {t('admin.identity.refresh')}
        </Button>
        <span className="text-sm text-muted-foreground">
          {loading
            ? t('common.loading')
            : t('admin.users.toolbar.totalUsers', { count: total })}
        </span>
      </div>

      <BatchActionBar count={selection.count} onClear={selection.clear}>
        {canWriteUsers && (
          <>
            <Button
              size="sm"
              variant="outline"
              disabled={batchStatusRunning}
              onClick={() => setBatchStatusTarget(true)}
            >
              <UserCheck className="mr-1 h-4 w-4" />
              {t('admin.identity.users.batchEnable')}
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={batchStatusRunning}
              onClick={() => setBatchStatusTarget(false)}
            >
              <UserX className="mr-1 h-4 w-4" />
              {t('admin.identity.users.batchDisable')}
            </Button>
          </>
        )}
      </BatchActionBar>

      <CreateUserDialog
        open={createUserOpen}
        onOpenChange={setCreateUserOpen}
        onCreated={() => fetchUsers(
          page,
          filtersRef.current.mcpFilter,
          filtersRef.current.a2aFilter,
          filtersRef.current.roleFilter === 'all' ? undefined : filtersRef.current.roleFilter,
          filtersRef.current.searchQuery,
        )}
      />

      {/* 待注销账户(超管): 恢复期内撤销注销请求 */}
      {isSuperAdmin && (
        <section className="rounded-lg border" aria-labelledby="pending-deletion-heading">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b px-4 py-3">
            <div className="min-w-0">
              <h3 id="pending-deletion-heading" className="text-sm font-medium">
                {t('admin.users.pendingDeletion.title')}
              </h3>
              <p className="mt-1 text-xs text-muted-foreground">
                {t('admin.users.pendingDeletion.description')}
              </p>
            </div>
            <Button
              type="button"
              size="sm"
              variant="outline"
              className="cursor-pointer"
              onClick={() => void loadPendingDeletions()}
              disabled={pendingDeletionsState === 'loading'}
            >
              <RefreshIcon
                spinning={pendingDeletionsState === 'loading'}
                className="h-4 w-4"
              />
              {t('admin.users.pendingDeletion.refresh')}
            </Button>
          </div>

          <RefreshableContent
            refreshing={
              pendingDeletionsState === 'loading' && pendingDeletions.length > 0
            }
          >
          {pendingDeletionsState === 'loading' && pendingDeletions.length === 0 ? (
            <div className="flex items-center gap-2 px-4 py-3 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
              {t('admin.users.pendingDeletion.loading')}
            </div>
          ) : pendingDeletionsState === 'error' ? (
            <p className="px-4 py-3 text-sm text-muted-foreground">
              {t('admin.users.pendingDeletion.loadFailed')}
            </p>
          ) : pendingDeletions.length === 0 ? (
            <p className={cn('px-4 py-3 text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
              {t('admin.users.pendingDeletion.empty')}
            </p>
          ) : (
            <ul className={cn('divide-y', motionEnabled && 'motion-fade-up')}>
              {pendingDeletions.map((item, index) => (
                <li
                  key={item.user_id}
                  className={cn(
                    'flex flex-wrap items-center justify-between gap-3 px-4 py-3',
                    motionEnabled && 'motion-list-item',
                  )}
                  style={
                    motionEnabled
                      ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                      : undefined
                  }
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">
                      {item.username_masked}
                      {item.display_name_masked ? ` · ${item.display_name_masked}` : ''}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {t('admin.users.pendingDeletion.requestedAt')}:{' '}
                      {item.deletion_requested_at
                        ? new Date(item.deletion_requested_at).toLocaleString(locale)
                        : '-'}
                      {' · '}
                      {t('admin.users.pendingDeletion.dueAt')}:{' '}
                      {item.deletion_due_at
                        ? new Date(item.deletion_due_at).toLocaleString(locale)
                        : '-'}
                      {' · '}
                      {t('admin.users.pendingDeletion.attempts', { count: item.cleanup_attempts })}
                    </p>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="cursor-pointer"
                    onClick={() => setCancelDeletionTarget(item)}
                  >
                    {t('admin.users.pendingDeletion.cancel')}
                  </Button>
                </li>
              ))}
            </ul>
          )}
          </RefreshableContent>
        </section>
      )}

      {/* 用户列表 */}
      {users.length === 0 && !loading ? (
        <div className={cn('flex-1 text-center py-16 text-muted-foreground', motionEnabled && 'motion-fade-up')}>
          <p>{t('admin.users.empty')}</p>
        </div>
      ) : (
        <RefreshableContent
          refreshing={refreshing && users.length > 0}
          className="flex min-h-0 flex-1 flex-col"
          contentClassName="flex min-h-0 flex-1 flex-col"
        >
        <div ref={listScrollRef} className="min-h-0 flex-1 overflow-y-auto">
          <div className={cn('rounded-lg border overflow-x-auto', motionEnabled && 'motion-fade-up')}>
          <table className="w-full min-w-[1120px] table-auto border-collapse">
            {/* 表头 */}
            <thead>
              <tr className="border-b bg-muted/50 text-xs font-medium text-muted-foreground">
                <th scope="col" className="w-10 py-2.5 pl-4 pr-1 text-left align-middle">
                  <input
                    type="checkbox"
                    className="accent-primary"
                    aria-label={t('admin.identity.batch.selectAll')}
                    checked={users.length > 0 && users.every((user) => selection.selected.has(user.user_id))}
                    onChange={(event) => selection.toggleAll(
                      users.map((user) => user.user_id),
                      event.target.checked,
                    )}
                  />
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-left align-middle">
                  {t('admin.users.table.username')}
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-left align-middle">
                  {t('admin.users.table.phone')}
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-left align-middle">
                  {t('admin.users.table.role')}
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-left align-middle">
                  {t('admin.users.table.plan')}
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-left align-middle">
                  {t('admin.users.table.status')}
                </th>
                <th scope="col" className="px-3 py-2.5 text-center align-middle">MCP</th>
                <th scope="col" className="px-3 py-2.5 text-center align-middle">A2A</th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-left align-middle">
                  {t('admin.users.table.createdAt')}
                </th>
                <th scope="col" className="whitespace-nowrap py-2.5 pl-3 pr-4 text-right align-middle">
                  {t('admin.users.table.actions')}
                </th>
              </tr>
            </thead>
            {/* 表体 */}
            <tbody>
            {users.map((user, index) => {
            const isProtectedUser = user.role === 'super_admin'
            /** 超管/管理员默认拥有全部平台权限: MCP/A2A列展示「全部」 */
            const isPrivilegedRole = isProtectedUser || user.role === 'admin'
            /** 是否为当前登录账户: 管理员不可禁用自己 */
            const isSelf = currentUser?.user_id === user.user_id
            const mcpCount = user.mcp_count ?? 0
            const a2aCount = user.a2a_count ?? 0
            const planLabel = resolveUserPlanLabel(user, t)
            const planExempt = isPlanExemptRole(user.role)
            return (
              <tr
                key={user.user_id}
                className={cn(
                  'border-b last:border-b-0 hover:bg-muted/30 transition-colors',
                  motionEnabled && 'motion-list-item',
                )}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                    : undefined
                }
              >
                {/* 多选(批量启停/导出基于当前页选择) */}
                <td className="w-10 py-3 pl-4 pr-1 align-middle">
                  <input
                    type="checkbox"
                    className="accent-primary"
                    aria-label={t('admin.identity.batch.selectRow', { name: user.username })}
                    checked={selection.isSelected(user.user_id)}
                    onChange={() => selection.toggle(user.user_id)}
                  />
                </td>
                {/* 用户名 */}
                <td className="px-3 py-3 align-middle">
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-sm truncate">{user.username}</span>
                    {isProtectedUser && (
                      <span className="shrink-0 whitespace-nowrap text-xs text-muted-foreground">
                        {t('admin.users.protected')}
                      </span>
                    )}
                  </div>
                  {user.display_name && (
                    <span className="mt-0.5 block text-xs text-muted-foreground">
                      {user.display_name}
                    </span>
                  )}
                </td>
                {/* 手机号 */}
                <td className="whitespace-nowrap px-3 py-3 align-middle text-sm text-muted-foreground">
                  {user.phone || '-'}
                </td>
                {/* 角色(需 admin.users.write,受保护账户只读;平台管理员附加显示管理域) */}
                <td className="px-3 py-3 align-middle">
                  {canWriteUsers && !isProtectedUser ? (
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <button className="cursor-pointer outline-none">
                          {renderRoleBadge(user.role)}
                        </button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="start">
                        {ASSIGNABLE_ROLE_OPTIONS.map((opt) => (
                          <DropdownMenuItem
                            key={opt.value}
                            onClick={() => handleUpdateRole(user, opt.value)}
                            className="cursor-pointer"
                          >
                            {opt.value === 'admin' ? (
                              <Shield className="h-4 w-4 mr-2" />
                            ) : (
                              <UserIcon className="h-4 w-4 mr-2" />
                            )}
                            {t(opt.labelKey)}
                          </DropdownMenuItem>
                        ))}
                      </DropdownMenuContent>
                    </DropdownMenu>
                  ) : (
                    renderRoleBadge(user.role)
                  )}
                  {user.org_count ? (
                    <span className="mt-1 block whitespace-nowrap text-xs text-muted-foreground">
                      {t('admin.users.table.orgCount', { count: user.org_count })}
                    </span>
                  ) : null}
                </td>
                {/* 套餐信息（独立列，自适应宽度、不截断不换行） */}
                <td className="whitespace-nowrap px-3 py-3 align-middle">
                  <div className="flex items-center whitespace-nowrap">
                    {planLabel ? (
                      <Badge variant="outline" className="whitespace-nowrap text-xs">
                        {planLabel}
                      </Badge>
                    ) : planExempt ? (
                      <Badge variant="secondary" className="whitespace-nowrap text-xs">
                        {t('admin.users.planExempt')}
                      </Badge>
                    ) : (
                      <span className="text-xs text-muted-foreground">-</span>
                    )}
                  </div>
                </td>
                {/* 状态(超管账户受保护不可禁用;管理员不可禁用自己;写码控制启停) */}
                <td className="whitespace-nowrap px-3 py-3 align-middle">
                  <div className="flex items-center gap-2 whitespace-nowrap">
                    <Switch
                      checked={user.is_active}
                      onCheckedChange={() => handleToggleStatus(user)}
                      disabled={isProtectedUser || isSelf || !canWriteUsers}
                      title={isSelf
                        ? t('admin.users.action.cannotDisableSelf')
                        : isProtectedUser
                          ? t('admin.users.protected')
                          : undefined}
                      className="data-[state=checked]:bg-success-600 dark:data-[state=checked]:bg-success-500"
                    />
                    <span className={`text-xs ${user.is_active ? 'text-success-600 dark:text-success-400' : 'text-muted-foreground'}`}>
                      {isSelf
                        ? t('admin.users.status.currentAccount')
                        : user.is_active
                          ? t('admin.users.status.enabled')
                          : t('admin.users.status.disabled')}
                    </span>
                  </div>
                </td>
                {/* MCP授权数(点击管理MCP授权与个人密钥;特权角色同样需配置密钥) */}
                <td className="px-3 py-3 text-center align-middle">
                  <button
                    onClick={() => setPermDialog({ open: true, user, mode: 'mcp' })}
                    className="cursor-pointer text-xs text-primary hover:underline"
                    title={t('admin.users.action.manageMcp')}
                  >
                    {mcpCount}
                  </button>
                </td>
                {/* A2A授权数(点击仅配置A2A权限;平台管理员只读) */}
                <td className="px-3 py-3 text-center align-middle">
                  {isPlatformAdmin ? (
                    <span
                      className="text-xs text-muted-foreground"
                      title={t('admin.users.action.onlySuperAdminA2a')}
                    >
                      {isPrivilegedRole ? t('admin.users.action.all') : a2aCount}
                    </span>
                  ) : (
                    <button
                      onClick={() => setPermDialog({ open: true, user, mode: 'a2a' })}
                      className="cursor-pointer text-xs text-primary hover:underline"
                      title={t('admin.users.action.manageA2a')}
                    >
                      {isPrivilegedRole ? t('admin.users.action.all') : a2aCount}
                    </button>
                  )}
                </td>
                {/* 创建时间 */}
                <td className="whitespace-nowrap px-3 py-3 align-middle text-xs text-muted-foreground">
                  {user.created_at ? new Date(user.created_at).toLocaleDateString('zh-CN') : '-'}
                </td>
                {/* 操作(按动作码; 平台管理员额外提供密钥入口; 受保护超管账户不可编辑/删除) */}
                <td className="py-3 pl-3 pr-4 align-middle">
                  <div className="flex items-center justify-end gap-1 whitespace-nowrap">
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-8 w-8 cursor-pointer text-muted-foreground hover:text-primary"
                      onClick={() => setDetailTarget(user)}
                      title={t('admin.identity.users.detail')}
                      aria-label={t('admin.identity.users.detail')}
                    >
                      <Eye className="h-4 w-4" />
                    </Button>
                    {(!isProtectedUser || isSuperAdmin) && (
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 cursor-pointer text-muted-foreground hover:text-primary"
                        onClick={() => handleSessionsClick(user)}
                        title={isPlatformAdmin
                          ? t('admin.users.action.viewSessionsPlatform')
                          : t('admin.users.action.viewSessions')}
                      >
                        <MessageSquare className="h-4 w-4" />
                      </Button>
                    )}
                    {isPlatformAdmin && (
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 cursor-pointer text-muted-foreground hover:text-primary"
                        onClick={() => setPermDialog({ open: true, user, mode: 'mcp' })}
                        title={t('admin.users.action.managePlatformKeys')}
                      >
                        <KeyRound className="h-4 w-4" />
                      </Button>
                    )}
                    {canWriteUsers && (!isProtectedUser || isSuperAdmin) && (
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 cursor-pointer text-muted-foreground hover:text-primary"
                        onClick={() => handleEditClick(user)}
                        title={t('admin.users.action.editProfile')}
                      >
                        <Pencil className="h-4 w-4" />
                      </Button>
                    )}
                    <PermissionGate code="admin.users.write">
                      {!isProtectedUser && (
                        <Button
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8 cursor-pointer text-destructive hover:text-destructive"
                          onClick={() => handleDeleteClick(user)}
                          title={t('admin.users.action.deleteUser')}
                          aria-label={t('admin.users.action.deleteUser')}
                        >
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      )}
                    </PermissionGate>
                  </div>
                </td>
              </tr>
            )
          })}
            </tbody>
          </table>
          </div>
        </div>
        </RefreshableContent>
      )}

      {/* 分页控件固定在列表底部: 不随表格行数与滚动位置移动 */}
      <DataPagination
        page={page}
        pageSize={pageSize}
        total={total}
        loading={loading}
        className="shrink-0"
        onPageChange={handlePageChange}
        onPageSizeChange={setPageSize}
      />

      {/* 用户级权限绑定弹窗(平台管理员进入仅密钥模式) */}
      <UserPermissionDialog
        open={permDialog.open}
        onOpenChange={(open) => setPermDialog({ open, user: permDialog.user, mode: permDialog.mode })}
        user={permDialog.user}
        mode={permDialog.mode}
        keysOnly={isPlatformAdmin}
        onSuccess={handlePermissionSaved}
      />

      {/* 删除确认弹窗 */}
      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) {
            setDeleteTarget(null)
            setDeleteImpact(null)
          }
        }}
        description={<>
          {t('admin.users.delete.confirmDescription', { name: deleteTarget?.username || '' })}
          {deleteImpact && deleteImpact.disposition.length > 0 && (
            <>
              <span className="mt-2 block text-destructive">
                {t('admin.users.delete.dispositionTitle')}
              </span>
              <ul className={cn('mt-1 space-y-1 text-xs', motionEnabled && 'motion-fade-up')}>
                {deleteImpact.disposition.map((item, index) => (
                  <li
                    key={item.asset_type}
                    className={cn('flex items-center justify-between gap-2', motionEnabled && 'motion-list-item')}
                    style={
                      motionEnabled
                        ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                        : undefined
                    }
                  >
                    <span>
                      {item.label} × {item.total}
                      {item.detail ? t('admin.users.delete.detailWrap', { detail: item.detail }) : ''}
                    </span>
                    <Badge variant="outline">{item.action_label}</Badge>
                  </li>
                ))}
              </ul>
            </>
          )}
          {deleteImpact && hasDeleteImpact(deleteImpact) && !deleteArchiveAssets && (
            <span className="mt-2 block">
              {t('admin.users.delete.archiveRequired')}
            </span>
          )}
        </>}
        loading={deleting}
        onConfirm={handleDelete}
      >
        {deleteImpact && hasDeleteImpact(deleteImpact) && (
          <div className="space-y-2 rounded-md border p-3 text-sm">
            <label className="flex cursor-pointer items-start gap-2">
              <input
                type="checkbox"
                className="mt-0.5 accent-destructive-600"
                checked={deleteArchiveAssets}
                onChange={(event) => setDeleteArchiveAssets(event.target.checked)}
              />
              <span>
                <span className="font-medium">{t('admin.users.delete.archiveTitle')}</span>
                <span className="mt-0.5 block text-xs text-muted-foreground">
                  {t('admin.users.delete.archiveHint')}
                </span>
              </span>
            </label>
            {!deleteArchiveAssets
              && (deleteImpact.bots.public > 0 || deleteImpact.inbound_clients.active_last_30d > 0) && (
              <div className="space-y-2 border-t pt-2">
                {deleteImpact.bots.public > 0 && (
                  <label className="flex cursor-pointer items-start gap-2">
                    <input
                      type="checkbox"
                      className="mt-0.5 accent-destructive-600"
                      checked={deleteForcePublic}
                      onChange={(event) => setDeleteForcePublic(event.target.checked)}
                    />
                    <span>
                      {t('admin.users.delete.forcePublic', { count: deleteImpact.bots.public })}
                    </span>
                  </label>
                )}
                {deleteImpact.inbound_clients.active_last_30d > 0 && (
                  <label className="flex cursor-pointer items-start gap-2">
                    <input
                      type="checkbox"
                      className="mt-0.5 accent-destructive-600"
                      checked={deleteRevokeInbound}
                      onChange={(event) => setDeleteRevokeInbound(event.target.checked)}
                    />
                    <span>
                      {t('admin.users.delete.revokeInbound', {
                        count: deleteImpact.inbound_clients.active_last_30d,
                      })}
                    </span>
                  </label>
                )}
              </div>
            )}
          </div>
        )}
      </ConfirmDialog>

      {/* 编辑用户基本信息弹窗 */}
      <EditUserProfileDialog
        open={editTarget !== null}
        onOpenChange={(open) => !open && setEditTarget(null)}
        user={editTarget}
        canEditRole={canWriteUsers}
        canCancelPlan={can('billing.plan.manage')}
        subscriptionPlanEnabled={features.subscription_plan}
        roleLabel={roleLabel}
        onSuccess={handleProfileUpdated}
      />

      {/* 查看用户会话弹窗 */}
      <UserSessionsDialog
        open={sessionsTarget !== null}
        onOpenChange={(open) => !open && setSessionsTarget(null)}
        user={sessionsTarget}
      />

      {/* 撤销待注销确认 */}
      <ConfirmDialog
        open={cancelDeletionTarget !== null}
        onOpenChange={(open) => {
          if (!open) setCancelDeletionTarget(null)
        }}
        title={t('admin.users.pendingDeletion.cancelTitle')}
        description={t('admin.users.pendingDeletion.cancelDescription', {
          name: cancelDeletionTarget?.username_masked || '',
        })}
        confirmText={t('admin.users.pendingDeletion.cancel')}
        loading={cancellingDeletion}
        onConfirm={() => void handleCancelDeletion()}
      />

      {/* 批量启用/禁用确认 */}
      <ConfirmDialog
        open={batchStatusTarget !== null}
        onOpenChange={(open) => {
          if (!open) setBatchStatusTarget(null)
        }}
        title={batchStatusTarget
          ? t('admin.identity.users.batchEnableTitle')
          : t('admin.identity.users.batchDisableTitle')}
        description={batchStatusTarget
          ? t('admin.identity.users.batchEnableDescription', { count: selection.count })
          : t('admin.identity.users.batchDisableDescription', { count: selection.count })}
        confirmText={batchStatusTarget
          ? t('admin.identity.users.batchEnable')
          : t('admin.identity.users.batchDisable')}
        destructive={batchStatusTarget === false}
        loading={batchStatusRunning}
        onConfirm={() => void handleBatchStatus()}
      />

      {/* 用户详情(有效权限与权益只读预览) */}
      <UserDetailDialog
        user={detailTarget}
        onClose={() => setDetailTarget(null)}
      />

      {/* 批量导入用户（逐行创建，失败行单独列出） */}
      <CsvImportDialog<{
        username: string
        password: string
        phone: string
        email: string
        role: 'user' | 'admin'
      }>
        open={importOpen}
        onOpenChange={setImportOpen}
        title={t('admin.identity.users.importTitle')}
        description={t('admin.identity.users.importDescription')}
        headers={[
          t('admin.identity.users.csvUsername'),
          t('admin.identity.users.csvPassword'),
          t('admin.identity.users.csvEmail'),
          t('admin.identity.users.csvPhone'),
          t('admin.identity.users.csvRole'),
        ]}
        templateName="users-template.csv"
        parseRow={(record) => {
          const username = (record[t('admin.identity.users.csvUsername')] || record.username || '').trim()
          const password = (record[t('admin.identity.users.csvPassword')] || record.password || '').trim()
          const email = (record[t('admin.identity.users.csvEmail')] || record.email || '').trim()
          const phone = (record[t('admin.identity.users.csvPhone')] || record.phone || '').trim()
          const rawRole = (record[t('admin.identity.users.csvRole')] || record.role || 'user').trim().toLowerCase()
          if (!username) {
            return { ok: false, reason: t('admin.identity.org.importMissing', { field: t('admin.identity.users.csvUsername') }) }
          }
          if (importNamesRef.current.has(username)) {
            return { ok: false, reason: t('admin.identity.users.importDuplicateUsername') }
          }
          if (password.length < 8) {
            return { ok: false, reason: t('admin.identity.users.importPasswordTooShort') }
          }
          if (!phone && !email) {
            return { ok: false, reason: t('admin.identity.users.importMissingContact') }
          }
          const role = rawRole === 'admin' || rawRole === t('admin.users.role.admin').toLowerCase()
            ? 'admin'
            : rawRole === 'user' || rawRole === t('admin.users.role.user').toLowerCase()
              ? 'user'
              : null
          if (!role) {
            return { ok: false, reason: t('admin.identity.users.importInvalidRole') }
          }
          importNamesRef.current.add(username)
          return { ok: true, value: { username, password, phone, email, role } }
        }}
        execute={(value) => adminApi.createUser({
          username: value.username,
          password: value.password,
          phone: value.phone || undefined,
          email: value.email || undefined,
          role: value.role,
        })}
        onImported={refreshCurrentPage}
      />
    </div>
  )
}

function CreateUserDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  onCreated: () => void
}) {
  const { t } = useI18n()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [phone, setPhone] = useState('')
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<'user' | 'admin'>('user')
  const [saving, setSaving] = useState(false)

  const reset = () => {
    setUsername('')
    setPassword('')
    setPhone('')
    setEmail('')
    setRole('user')
  }

  const create = async () => {
    if (!username.trim() || password.length < 8 || (!phone.trim() && !email.trim())) return
    setSaving(true)
    try {
      await adminApi.createUser({ username: username.trim(), password, phone, email, role })
      toast.success(t('admin.users.create.success'))
      onOpenChange(false)
      reset()
      onCreated()
    } catch {
      toast.error(t('admin.users.create.failed'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => { onOpenChange(next); if (!next) reset() }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('admin.users.create.title')}</DialogTitle>
          <DialogDescription>{t('admin.users.create.description')}</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1">
            <Label htmlFor="create-user-username">{t('admin.users.create.username')}</Label>
            <Input id="create-user-username" value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="off" />
          </div>
          <div className="space-y-1">
            <Label htmlFor="create-user-password">{t('admin.users.create.password')}</Label>
            <Input id="create-user-password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="new-password" />
          </div>
          <div className="space-y-1">
            <Label htmlFor="create-user-phone">{t('admin.users.create.phone')}</Label>
            <Input id="create-user-phone" value={phone} onChange={(event) => setPhone(event.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="create-user-email">{t('admin.users.create.email')}</Label>
            <Input id="create-user-email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="create-user-role">{t('admin.users.create.role')}</Label>
            <Select
              value={role}
              onValueChange={(value) => setRole(value as 'user' | 'admin')}
            >
              <SelectTrigger id="create-user-role" className="h-9">
                <SelectValue
                  placeholder={t(
                    role === 'admin' ? 'admin.users.role.admin' : 'admin.users.role.user',
                  )}
                />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="user">{t('admin.users.role.user')}</SelectItem>
                <SelectItem value="admin">{t('admin.users.role.admin')}</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={saving}>{t('common.cancel')}</Button>
          <Button onClick={create} disabled={saving || !username.trim() || password.length < 8 || (!phone.trim() && !email.trim())}>
            {saving ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
            {t('admin.users.create.submit')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

// ==================== 用户级权限绑定弹窗 ====================

type UserPermissionDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  user: AdminUser | null
  /** 权限类型: mcp=仅MCP权限, a2a=仅A2A权限 */
  mode: 'mcp' | 'a2a'
  /** 平台管理员仅可更新已授权服务的个人密钥，不可改变授权勾选 */
  keysOnly?: boolean
  onSuccess: () => void
}>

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
function UserPermissionDialog({ open, onOpenChange, user, mode, keysOnly, onSuccess }: UserPermissionDialogProps) {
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

  const currentList = mode === 'mcp' ? filteredMcpServers : filteredA2aServers
  const currentSelected = mode === 'mcp' ? selectedMcp : selectedA2a
  const currentKey = mode === 'mcp' ? 'server_name' : 'id'
  const allList = mode === 'mcp' ? mcpServers : a2aServers

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t('admin.users.perm.title', { mode: modeLabel, name: user?.username || '' })}</DialogTitle>
          <DialogDescription>
            {limited
              ? t('admin.users.perm.descKeysOnly')
              : mode === 'mcp'
                ? t(isPrivilegedUser
                  ? 'admin.users.perm.descMcpPrivileged'
                  : 'admin.users.perm.descMcp')
                : t('admin.users.perm.descA2a')}
          </DialogDescription>
        </DialogHeader>

        {isPrivileged ? (
          <div className="py-6 text-center text-sm text-muted-foreground">
            <ShieldCheck className="h-8 w-8 mx-auto mb-2 text-primary" />
            {t(user?.role === 'super_admin'
              ? 'admin.users.perm.privilegedSuperAdmin'
              : 'admin.users.perm.privilegedAdmin')}
          </div>
        ) : loading ? (
          <div className="py-8 text-center text-sm text-muted-foreground">
            <Loader2 className="h-5 w-5 mx-auto mb-2 animate-spin" />
            {t('common.loading')}
          </div>
        ) : allList.length === 0 ? (
          <div className="py-6 text-center text-sm text-muted-foreground">
            {t('admin.users.perm.noAssignable', { mode: modeLabel })}
          </div>
        ) : (
          <div className="space-y-2">
            {/* 搜索框 + 全选/取消全选(仅密钥模式隐藏——授权不可改) */}
            <div className="flex items-center gap-2">
              <div className="relative flex-1">
                <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                <Input
                  placeholder={t('admin.users.perm.searchPlaceholder', { mode: modeLabel })}
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="pl-8 h-8 text-sm"
                />
              </div>
              {!limited && (
                <>
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-8 cursor-pointer text-xs flex-shrink-0"
                    onClick={() => handleSelectAll(true)}
                    disabled={currentList.length === 0}
                  >
                    {t('admin.users.perm.selectAll')}
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-8 cursor-pointer text-xs flex-shrink-0"
                    onClick={() => handleSelectAll(false)}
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
                      total: allList.length,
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
                currentList.map((s) => {
                  const key = s[currentKey as keyof typeof s] as string
                  const isSelected = currentSelected.has(key)
                  const isConfigured = apiKeysConfigured[key] === true
                  const edited = key in apiKeyEdits
                  return (
                    <div key={key}>
                      <div
                        className={`flex items-center justify-between gap-3 p-2 rounded-md border transition-colors ${
                          limited ? '' : 'cursor-pointer '
                        }${
                          isSelected ? 'bg-primary/5 border-primary/30' : 'hover:bg-muted/30'
                        }`}
                        onClick={limited ? undefined : () => mode === 'mcp' ? handleToggleMcp(key) : handleToggleA2a(key)}
                      >
                        <div className="min-w-0 flex-1">
                          <span className="text-sm font-medium">{key}</span>
                          {s.platform_name && (
                            <span className="text-xs text-muted-foreground ml-2">
                              ({s.platform_name})
                            </span>
                          )}
                          {mode === 'mcp' && isSelected && (
                            <span className={`text-xs ml-2 ${edited || isConfigured ? 'text-primary' : 'text-muted-foreground'}`}>
                              {edited
                                ? apiKeyEdits[key]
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
                          onCheckedChange={() => mode === 'mcp' ? handleToggleMcp(key) : handleToggleA2a(key)}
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
                            value={apiKeyEdits[key] ?? ''}
                            onChange={(e) =>
                              setApiKeyEdits((prev) => ({ ...prev, [key]: e.target.value }))
                            }
                          />
                          {isConfigured && (
                            <Button
                              variant="ghost"
                              size="sm"
                              className="h-7 flex-shrink-0 cursor-pointer px-2 text-xs text-muted-foreground hover:text-destructive"
                              onClick={() =>
                                setApiKeyEdits((prev) => ({ ...prev, [key]: '' }))
                              }
                            >
                              {t('admin.users.perm.clearKey')}
                            </Button>
                          )}
                        </div>
                      )}
                    </div>
                  )
                })
              )}
            </div>
          </div>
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

// ==================== 编辑用户基本信息弹窗 ====================

type EditUserProfileDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  user: AdminUser | null
  /** 是否具备 admin.users.write：可修改角色与登录密码 */
  canEditRole: boolean
  /** 是否具备 billing.plan.manage：可触发取消套餐 */
  canCancelPlan: boolean
  /** 订阅计划功能开关（关闭时隐藏套餐操作入口） */
  subscriptionPlanEnabled: boolean
  /** 角色展示名（来自角色表，可被平台管理员改名） */
  roleLabel: (role: UserRole) => string
  onSuccess: () => void
}>

/** 手机号校验: 11位数字(允许为空) */
const PHONE_REGEX = /^1[3-9]\d{9}$/
/** 邮箱校验(基础格式,允许为空) */
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/**
 * 编辑用户信息弹窗
 *
 * 可编辑字段: 角色 / 显示名称 / 手机号 / 邮箱 / 头像URL；
 * 套餐信息区展示当前套餐并提供「取消套餐」（需 billing.plan.manage）。
 * - 打开时以用户当前信息预填
 * - 仅提交发生变化的字段(部分更新)
 * - 角色需 admin.users.write，且 super_admin 为受保护角色不可变更
 */
function EditUserProfileDialog({
  open,
  onOpenChange,
  user,
  canEditRole,
  canCancelPlan,
  subscriptionPlanEnabled,
  roleLabel,
  onSuccess,
}: EditUserProfileDialogProps) {
  const { t } = useI18n()
  const [role, setRole] = useState<UserRole>('user')
  const [displayName, setDisplayName] = useState('')
  const [phone, setPhone] = useState('')
  const [email, setEmail] = useState('')
  const [avatar, setAvatar] = useState('')
  /** 新登录密码(留空=不修改; 仅超管可见可填) */
  const [newPassword, setNewPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [errors, setErrors] = useState<{ phone?: string; email?: string; password?: string }>({})
  /** 取消套餐二次确认弹窗 */
  const [cancelPlanOpen, setCancelPlanOpen] = useState(false)
  const [cancelingPlan, setCancelingPlan] = useState(false)

  /** 目标账户是否为受保护的超管: 其角色不可修改 */
  const targetIsSuperAdmin = user?.role === 'super_admin'
  /** 是否允许修改角色(具备写码且目标非受保护账户) */
  const roleEditable = canEditRole && !targetIsSuperAdmin
  /** 当前套餐展示名与豁免标记 */
  const planLabel = user ? resolveUserPlanLabel(user, t) : null
  const planExempt = isPlanExemptRole(user?.role)
  const hasPlan = Boolean(planLabel)
  const canCancel = canCancelPlan && subscriptionPlanEnabled && hasPlan

  // 打开时以用户当前信息预填表单: 渲染期比较上一次的入参, 不用 effect 同步
  // 初值为 undefined 哨兵: 首次渲染也执行一次填充, 与改造前 effect 挂载即运行一致
  const [prevOpen, setPrevOpen] = useState<boolean | undefined>(undefined)
  const [prevUser, setPrevUser] = useState<AdminUser | null | undefined>(undefined)
  if (open !== prevOpen || user !== prevUser) {
    setPrevOpen(open)
    setPrevUser(user)
    if (open && user) {
      setRole(user.role)
      setDisplayName(user.display_name || '')
      setPhone(user.phone || '')
      setEmail(user.email || '')
      setAvatar(user.avatar || '')
      setNewPassword('')
      setErrors({})
      setCancelPlanOpen(false)
    }
  }

  /** 字段校验(手机号/邮箱格式,密码长度,允许为空) */
  const validate = (): boolean => {
    const next: { phone?: string; email?: string; password?: string } = {}
    if (phone && !PHONE_REGEX.test(phone)) {
      next.phone = t('admin.users.edit.phoneInvalid')
    }
    if (email && !EMAIL_REGEX.test(email)) {
      next.email = t('admin.users.edit.emailInvalid')
    }
    if (newPassword && newPassword.length < 8) {
      next.password = t('admin.users.edit.passwordTooShort')
    }
    setErrors(next)
    return Object.keys(next).length === 0
  }

  /** 确认取消套餐：调用后端事务取消并刷新列表 */
  const handleCancelPlan = async () => {
    if (!user) return
    setCancelingPlan(true)
    try {
      await adminApi.cancelUserSubscription(user.user_id)
      toast.success(t('admin.users.edit.cancelPlanSuccess', { name: user.username }))
      setCancelPlanOpen(false)
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.users.edit.cancelPlanFailed'))
    } finally {
      setCancelingPlan(false)
    }
  }

  const handleSubmit = async () => {
    if (!user) return
    if (!validate()) return

    // 仅提交发生变化的字段(部分更新,避免覆盖未修改的数据)
    const params: UpdateUserProfileParams = {}
    if (displayName !== (user.display_name || '')) params.display_name = displayName
    if (phone !== (user.phone || '')) params.phone = phone
    if (email !== (user.email || '')) params.email = email
    if (avatar !== (user.avatar || '')) params.avatar = avatar

    // 角色变更(需 admin.users.write,角色有独立端点)
    const roleChanged = roleEditable && role !== user.role
    // 登录密码变更(留空表示不修改)
    const passwordChanged = canEditRole && newPassword.length > 0

    // 无任何变化时直接关闭
    if (Object.keys(params).length === 0 && !roleChanged && !passwordChanged) {
      toast.info(t('admin.users.edit.noChanges'))
      onOpenChange(false)
      return
    }

    setSubmitting(true)
    try {
      if (roleChanged) {
        await adminApi.updateUserRole(user.user_id, role)
      }
      if (Object.keys(params).length > 0) {
        await adminApi.updateUserProfile(user.user_id, params)
      }
      if (passwordChanged) {
        await adminApi.setUserPassword(user.user_id, newPassword)
      }
      toast.success(t(
        passwordChanged
          ? 'admin.users.edit.updatedWithPassword'
          : 'admin.users.edit.updated',
        { name: user.username },
      ))
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.users.edit.failed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <>
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {t('admin.users.edit.title', { name: user?.username || '' })}
          </DialogTitle>
          <DialogDescription>
            {canEditRole
              ? t('admin.users.edit.descFull')
              : t('admin.users.edit.descLimited')}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-2">
          {/* 角色(需 admin.users.write,受保护账户只读) */}
          <div className="space-y-1.5">
            <Label>{t('admin.users.table.role')}</Label>
            {roleEditable ? (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    variant="outline"
                    className="w-full justify-between cursor-pointer focus-visible:ring-0 font-normal"
                  >
                    <span className="flex items-center gap-2">
                      {role === 'admin' ? (
                        <Shield className="h-4 w-4" />
                      ) : (
                        <UserIcon className="h-4 w-4" />
                      )}
                      {roleLabel(role)}
                    </span>
                    <ChevronDown className="h-4 w-4 opacity-50" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent
                  align="start"
                  className="w-[var(--radix-dropdown-menu-trigger-width)]"
                >
                  {ASSIGNABLE_ROLE_OPTIONS.map((opt) => (
                    <DropdownMenuItem
                      key={opt.value}
                      onClick={() => setRole(opt.value)}
                      className="cursor-pointer"
                    >
                      {opt.value === 'admin' ? (
                        <Shield className="h-4 w-4 mr-2" />
                      ) : (
                        <UserIcon className="h-4 w-4 mr-2" />
                      )}
                      {t(opt.labelKey)}
                    </DropdownMenuItem>
                  ))}
                </DropdownMenuContent>
              </DropdownMenu>
            ) : (
              <div className="flex items-center gap-2">
                <Badge variant="secondary" className="font-normal">
                  {roleLabel(role)}
                </Badge>
                <span className="text-xs text-muted-foreground">
                  {targetIsSuperAdmin
                    ? t('admin.users.edit.roleProtected')
                    : t('admin.users.edit.roleReadonly')}
                </span>
              </div>
            )}
          </div>
          {/* 套餐信息与取消套餐 */}
          <div className="space-y-1.5 border-t border-border pt-4">
            <Label>{t('admin.users.edit.planSection')}</Label>
            <div className="flex items-center justify-between gap-2 rounded-md border border-border/60 bg-muted/30 px-3 py-2">
              <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                {planLabel ? (
                  <Badge variant="outline" className="whitespace-nowrap text-xs">
                    {planLabel}
                  </Badge>
                ) : (
                  <span className="text-xs text-muted-foreground">
                    {t('admin.users.edit.noPlan')}
                  </span>
                )}
                {planExempt && (
                  <Badge variant="secondary" className="whitespace-nowrap text-xs">
                    {t('admin.users.planExempt')}
                  </Badge>
                )}
              </div>
              {canCancel && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-8 shrink-0 cursor-pointer text-destructive hover:bg-destructive/10 hover:text-destructive"
                  onClick={() => setCancelPlanOpen(true)}
                >
                  <Ban className="size-3.5" aria-hidden />
                  {t('admin.users.edit.cancelPlan')}
                </Button>
              )}
            </div>
            {planExempt && (
              <p className="text-xs text-muted-foreground">
                {t('admin.users.edit.planExemptHint')}
              </p>
            )}
          </div>
          {/* 显示名称 */}
          <div className="space-y-1.5">
            <Label htmlFor="profile-display-name">{t('admin.users.edit.displayName')}</Label>
            <Input
              id="profile-display-name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder={t('admin.users.edit.displayNamePlaceholder')}
              maxLength={64}
            />
          </div>
          {/* 手机号 */}
          <div className="space-y-1.5">
            <Label htmlFor="profile-phone">{t('admin.users.table.phone')}</Label>
            <Input
              id="profile-phone"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder={t('admin.users.edit.phonePlaceholder')}
              maxLength={20}
            />
            {errors.phone && (
              <p className="text-xs text-destructive">{errors.phone}</p>
            )}
          </div>
          {/* 邮箱 */}
          <div className="space-y-1.5">
            <Label htmlFor="profile-email">{t('admin.users.edit.email')}</Label>
            <Input
              id="profile-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={t('admin.users.edit.emailPlaceholder')}
              maxLength={128}
            />
            {errors.email && (
              <p className="text-xs text-destructive">{errors.email}</p>
            )}
          </div>
          {/* 头像URL */}
          <div className="space-y-1.5">
            <Label htmlFor="profile-avatar">{t('admin.users.edit.avatar')}</Label>
            <Input
              id="profile-avatar"
              value={avatar}
              onChange={(e) => setAvatar(e.target.value)}
              placeholder={t('admin.users.edit.avatarPlaceholder')}
              maxLength={512}
            />
          </div>
          {/* 登录密码(仅超管可设置,留空不修改) */}
          {canEditRole && (
            <div className="space-y-1.5 border-t border-border pt-4">
              <Label htmlFor="profile-password">{t('admin.users.edit.password')}</Label>
              <div className="relative">
                <KeyRound className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  id="profile-password"
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder={t('admin.users.edit.passwordPlaceholder')}
                  autoComplete="new-password"
                  maxLength={64}
                  className="pl-10"
                />
              </div>
              {errors.password ? (
                <p className="text-xs text-destructive">{errors.password}</p>
              ) : (
                <p className="text-xs text-muted-foreground">
                  {t('admin.users.edit.passwordHint')}
                </p>
              )}
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={submitting}>
            {t('common.cancel')}
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting ? t('admin.users.saving') : t('common.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <ConfirmDialog
      open={cancelPlanOpen}
      onOpenChange={setCancelPlanOpen}
      title={t('admin.users.edit.cancelPlanConfirmTitle')}
      description={t('admin.users.edit.cancelPlanConfirmDescription', {
        name: user?.username || '',
        plan: planLabel || user?.plan_name || user?.plan_key || '',
      })}
      confirmText={t('admin.users.edit.cancelPlanConfirm')}
      cancelText={t('common.cancel')}
      loading={cancelingPlan}
      onConfirm={() => void handleCancelPlan()}
    />
  </>
  )
}

// ==================== 查看用户会话弹窗 ====================

/** 会话状态标签与样式映射(pending/running/waiting/completed四态) */
export const SESSION_STATUS_META: Record<string, { labelKey: MessageKey; className: string }> = {
  pending: { labelKey: 'admin.users.sessionStatus.pending', className: 'bg-muted text-muted-foreground border-border' },
  running: { labelKey: 'admin.users.sessionStatus.running', className: 'bg-info-50 dark:bg-info-950/40 text-info-700 dark:text-info-300 border-info-200 dark:border-info-800' },
  waiting: { labelKey: 'admin.users.sessionStatus.waiting', className: 'bg-warning-50 dark:bg-warning-950/40 text-warning-700 dark:text-warning-300 border-warning-200 dark:border-warning-800' },
  completed: { labelKey: 'admin.users.sessionStatus.completed', className: 'bg-success-50 dark:bg-success-950/40 text-success-700 dark:text-success-300 border-success-200 dark:border-success-800' },
}

/** 未知状态兜底样式 */
const SESSION_STATUS_UNKNOWN = {
  labelKey: 'admin.users.sessionStatus.unknown' as MessageKey,
  className: 'bg-muted text-muted-foreground border-border',
}

/**
 * 会话时间展示格式化: 当天显示时分,今年显示月日+时分,更早显示完整日期
 *
 * 导出供单元测试使用。
 */
export function formatSessionListTime(isoTime?: string | null): string {
  if (!isoTime) return '-'
  const date = new Date(isoTime)
  if (Number.isNaN(date.getTime())) return '-'
  const now = new Date()
  const sameDay = date.toDateString() === now.toDateString()
  if (sameDay) {
    return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  }
  const sameYear = date.getFullYear() === now.getFullYear()
  return date.toLocaleDateString(
    'zh-CN',
    sameYear
      ? { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }
      : { year: 'numeric', month: '2-digit', day: '2-digit' },
  )
}

type UserSessionsDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  user: AdminUser | null
}>

type UserSessionDetailDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  session: Session | null
}>

/**
 * 用户会话详情弹窗(只读)
 *
 * 复用会话详情页的消息时间线与计划面板样式, 在用户管理内直接查看,
 * 关闭后回到会话列表继续查看其他会话, 不离开系统管理页。
 */
function UserSessionDetailDialog({ open, onOpenChange, session }: UserSessionDetailDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="w-[80vw] max-w-none sm:max-w-none h-[85vh] p-0 gap-0 flex flex-col overflow-hidden">
        {session ? (
          <UserSessionDetailContent
            key={session.session_id}
            session={session}
            onClose={() => onOpenChange(false)}
          />
        ) : null}
      </DialogContent>
    </Dialog>
  )
}

function UserSessionDetailContent({
  session,
  onClose,
}: {
  session: Session
  onClose: () => void
}) {
  // skipEmptyStream=true: 只读快照, 不打开 chat 空流(他人会话会被归属校验拒绝)
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const { session: detail, files, events, loading, error } = useSessionDetail(session.session_id, true)
  const timeline = useMemo(() => eventsToTimeline(events), [events])
  const planSteps = useMemo(() => getLatestPlanFromEvents(events), [events])
  const meta = SESSION_STATUS_META[detail?.status ?? session.status] || SESSION_STATUS_UNKNOWN
  const title = detail?.title || session.title || t('admin.users.session.untitled')
  const hasSandbox = !!detail?.sandbox_id
  /**
   * 文件去重: 会话文件接口可能同时返回同一物理文件的重复记录
   * (事件回显等), 按 id 保留最后一条, 与会话详情页 SessionHeader 的去重口径一致。
   * 不能按 filepath 去重: 后端同路径跨轮交付物按版本共存返回(旧版本带 (vN)
   * 后缀、id 不同), 按 filepath 会把多版本合并成一条。
   */
  const uniqueFiles = useMemo(() => {
    const byKey = new Map<string, SessionFile>()
    for (const file of files) {
      byKey.set(file.id || file.filepath || file.filename, file)
    }
    return Array.from(byKey.values())
  }, [files])
  /** 右侧资源面板: 文件预览 / 沙箱远程桌面 */
  const [sideTab, setSideTab] = useState<'files' | 'vnc'>('files')
  const [previewFile, setPreviewFile] = useState<AttachmentFile | null>(null)
  /** 左侧主视图: 消息时间线 / S2聚合复盘(审计) */
  const [mainTab, setMainTab] = useState<'timeline' | 'replay'>('timeline')

  return (
    <>
      <DialogHeader className="shrink-0 border-b px-6 py-4 pr-12">
        <div className="flex min-w-0 items-center gap-2">
          <DialogTitle className="truncate" title={title}>
            {title}
          </DialogTitle>
          <Badge variant="outline" className={`px-1.5 py-0 text-xs flex-shrink-0 ${meta.className}`}>
            {t(meta.labelKey)}
          </Badge>
        </div>
        <DialogDescription>
          {t('admin.users.session.readonlyHeader')}{' '}
          <span className="font-mono">{session.session_id}</span>
        </DialogDescription>
      </DialogHeader>

      <div className="flex min-h-0 min-w-0 flex-1 flex-col md:flex-row">
        {/* 左侧: 消息时间线 / 聚合复盘(S2审计) */}
        <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
          <div className="flex shrink-0 items-center gap-1 border-b px-4 py-2">
            <Button
              size="sm"
              variant={mainTab === 'timeline' ? 'secondary' : 'ghost'}
              onClick={() => setMainTab('timeline')}
              className="cursor-pointer"
            >
              {t('admin.users.session.timeline')}
            </Button>
            <Button
              size="sm"
              variant={mainTab === 'replay' ? 'secondary' : 'ghost'}
              onClick={() => setMainTab('replay')}
              className="cursor-pointer"
            >
              {t('admin.users.session.replay')}
            </Button>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-6 py-4">
          {mainTab === 'replay' ? (
            <ReplayViewPanel sessionId={session.session_id} />
          ) : loading ? (
            <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
              <Loader2 className="mr-2 size-4 animate-spin" />
              {t('admin.users.session.loadingContent')}
            </div>
          ) : error ? (
            <div className="flex h-full items-center justify-center text-sm text-destructive">
              {error.message || t('admin.users.session.loadDetailFailed')}
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              <PlanPanel steps={planSteps} />
              {timeline.length === 0 ? (
                <p className="py-8 text-center text-sm text-muted-foreground">
                  {t('admin.users.session.noMessages')}
                </p>
              ) : (
                timeline.map((item, index) => {
                  const hasFollowingAction =
                    item.kind === 'thought' &&
                    timeline.slice(index + 1).some(
                      (t) => t.kind === 'step' || t.kind === 'tool' || t.kind === 'assistant',
                    )
                  return (
                    <ChatMessage
                      key={item.id}
                      item={item}
                      hasFollowingAction={hasFollowingAction}
                      sessionFiles={uniqueFiles}
                    />
                  )
                })
              )}
            </div>
          )}
          </div>
        </div>

        {/* 右侧: 文件 / 虚拟机 */}
        <aside className="flex h-64 shrink-0 flex-col border-t md:h-auto md:w-80 md:border-l md:border-t-0 lg:w-96">
          <div className="flex shrink-0 items-center gap-1 border-b px-3 py-2">
            <Button
              size="sm"
              variant={sideTab === 'files' ? 'secondary' : 'ghost'}
              onClick={() => {
                setSideTab('files')
                setPreviewFile(null)
              }}
            >
              {t('admin.users.session.files')}{uniqueFiles.length > 0 ? ` (${uniqueFiles.length})` : ''}
            </Button>
            <Button
              size="sm"
              variant={sideTab === 'vnc' ? 'secondary' : 'ghost'}
              onClick={() => {
                setSideTab('vnc')
                setPreviewFile(null)
              }}
            >
              {t('admin.users.session.vnc')}
            </Button>
          </div>

          <div className="min-h-0 flex-1">
            {sideTab === 'files' ? (
              previewFile ? (
                <FilePreviewPanel file={previewFile} onClose={() => setPreviewFile(null)} />
              ) : loading ? (
                <div className="flex h-full items-center justify-center text-xs text-muted-foreground">
                  {t('admin.users.session.loadingFiles')}
                </div>
              ) : uniqueFiles.length === 0 ? (
                <div className="flex h-full items-center justify-center px-4 text-center text-xs text-muted-foreground">
                  {t('admin.users.session.noFiles')}
                </div>
              ) : (
                <div className="h-full overflow-y-auto p-3">
                  <div className={cn('flex flex-col gap-1.5', motionEnabled && 'motion-fade-up')}>
                    {uniqueFiles.map((file, index) => (
                      <button
                        key={file.id}
                        type="button"
                        onClick={() => setPreviewFile(sessionFileToAttachment(file))}
                        className={cn(
                          'flex w-full items-center gap-2 rounded-md border px-2.5 py-2 text-left transition-colors hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50 cursor-pointer',
                          motionEnabled && 'motion-list-item',
                        )}
                        style={
                          motionEnabled
                            ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                            : undefined
                        }
                        title={t('admin.users.session.preview', { name: file.filename })}
                      >
                        <FileText className="size-4 shrink-0 text-muted-foreground" />
                        <span className="min-w-0 flex-1 truncate text-xs">{file.filename}</span>
                        <span className="shrink-0 text-xs text-muted-foreground">
                          {formatFileSize(file.size)}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )
            ) : hasSandbox ? (
              <EmbeddedVNC sessionId={session.session_id} />
            ) : (
              <div className="flex h-full items-center justify-center px-4 text-center text-xs text-muted-foreground">
                {t('admin.users.session.noSandbox')}
              </div>
            )}
          </div>
        </aside>
      </div>

      <DialogFooter className="shrink-0 border-t px-6 py-3 sm:justify-between">
        <span className="text-xs text-muted-foreground">
          {t('admin.users.session.readonlyFooter')}
        </span>
        <Button variant="outline" onClick={onClose}>
          {t('admin.users.session.close')}
        </Button>
      </DialogFooter>
    </>
  )
}

/**
 * 查看用户会话弹窗
 *
 * 打开时拉取该用户全部任务会话,列表展示: 标题/状态徽章/自动化任务标识/
 * 最新消息摘要/相对时间/未读数;点击会话在当前弹窗上叠开只读详情,
 * 关闭详情后仍在列表中,可直接继续查看其他会话。
 */
function UserSessionsDialog({ open, onOpenChange, user }: UserSessionsDialogProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [sessions, setSessions] = useState<Session[]>([])
  const [loading, setLoading] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [detailSession, setDetailSession] = useState<Session | null>(null)

  /** 点击会话行: 打开只读详情弹窗, 不离开用户管理页 */
  const handleOpenSessionDetail = useCallback((session: Session) => {
    setDetailSession(session)
  }, [])

  /** 关闭会话列表时同步关闭详情, 避免下次打开残留 */
  const handleOpenChange = useCallback((next: boolean) => {
    if (!next) setDetailSession(null)
    onOpenChange(next)
  }, [onOpenChange])

  const loadSessions = useCallback(async () => {
    if (!user) return
    setLoading(true)
    try {
      const data = await adminApi.getUserSessions(user.user_id)
      setSessions(data.sessions || [])
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.users.sessions.loadFailed'))
      setSessions([])
    } finally {
      setLoading(false)
      setLoaded(true)
    }
  }, [user, t])

  useEffect(() => {
    if (open && user) {
      deferTask(() => {
        setLoaded(false)
        void loadSessions()
      })
    }
  }, [open, user, loadSessions])

  return (
    <>
      <Dialog open={open} onOpenChange={handleOpenChange}>
        <DialogContent className="sm:max-w-2xl max-h-[85vh] flex flex-col">
          <DialogHeader>
            <DialogTitle>
              {t('admin.users.sessions.title', { name: user?.username || '' })}
            </DialogTitle>
            <DialogDescription>
              {t('admin.users.sessions.description', {
                count: loading && !loaded ? '...' : sessions.length,
              })}
            </DialogDescription>
          </DialogHeader>

          {loading ? (
            <div className="py-10 text-center text-sm text-muted-foreground">
              <Loader2 className="h-5 w-5 mx-auto mb-2 animate-spin" />
              {t('common.loading')}
            </div>
          ) : !loaded ? null : sessions.length === 0 ? (
            <div className="py-10 text-center text-sm text-muted-foreground">
              {t('admin.users.sessions.empty')}
            </div>
          ) : (
            <div className={cn('space-y-1.5 overflow-y-auto flex-1 pr-1', motionEnabled && 'motion-fade-up')}>
              {sessions.map((session, index) => {
                const meta = SESSION_STATUS_META[session.status] || SESSION_STATUS_UNKNOWN
                return (
                  <div
                    key={session.session_id}
                    role="button"
                    tabIndex={0}
                    onClick={() => handleOpenSessionDetail(session)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        handleOpenSessionDetail(session)
                      }
                    }}
                    className={cn(
                      'w-full rounded-md border p-2.5 text-left hover:bg-muted/30 hover:border-primary/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50 transition-colors cursor-pointer',
                      motionEnabled && 'motion-list-item',
                    )}
                    style={
                      motionEnabled
                        ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                        : undefined
                    }
                    title={t('admin.users.sessions.openHint')}
                  >
                    <div className="flex items-center gap-2">
                      <Badge variant="outline" className={`px-1.5 py-0 text-xs flex-shrink-0 ${meta.className}`}>
                        {t(meta.labelKey)}
                      </Badge>
                      <span className="text-sm font-medium truncate flex-1">
                        {session.title || t('admin.users.session.untitled')}
                      </span>
                      {session.automation_task_type && (
                        <Badge variant="secondary" className="px-1.5 py-0 text-xs flex-shrink-0">
                          {session.automation_task_type === 'scheduled'
                            ? t('admin.users.sessions.automationScheduled')
                            : t('admin.users.sessions.automationTemplate')}
                        </Badge>
                      )}
                      {session.unread_message_count > 0 && (
                        <Badge className="px-1.5 py-0 text-xs flex-shrink-0">
                          {t('admin.users.sessions.unread', { count: session.unread_message_count })}
                        </Badge>
                      )}
                    </div>
                    {session.latest_message && (
                      <p className="text-xs text-muted-foreground mt-1 truncate">
                        {session.latest_message}
                      </p>
                    )}
                    <div className="flex items-center justify-between mt-1.5">
                      <span className="text-xs text-muted-foreground font-mono truncate">
                        {session.session_id}
                      </span>
                      <span className="text-xs text-muted-foreground flex-shrink-0 ml-2">
                        {formatSessionListTime(session.latest_message_at)}
                      </span>
                    </div>
                  </div>
                )
              })}
            </div>
          )}

          <DialogFooter>
            <Button variant="outline" onClick={() => handleOpenChange(false)}>
              {t('admin.users.session.close')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <UserSessionDetailDialog
        open={detailSession !== null}
        onOpenChange={(next) => !next && setDetailSession(null)}
        session={detailSession}
      />
    </>
  )
}
