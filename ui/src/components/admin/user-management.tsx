'use client'

import { useState, useCallback, useEffect, useRef, useMemo } from 'react'
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Badge } from '@/components/ui/badge'
import { toast } from 'sonner'
import {
  Trash2,
  Search,
  Shield,
  ShieldCheck,
  User as UserIcon,
  ChevronLeft,
  ChevronRight,
  Loader2,
  Pencil,
  MessageSquare,
  ChevronDown,
  KeyRound,
  FileText,
} from 'lucide-react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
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
import {
  eventsToTimeline,
  getLatestPlanFromEvents,
  sessionFileToAttachment,
  type AttachmentFile,
} from '@/lib/session-events'
import { formatFileSize } from '@/lib/utils'
import { adminApi } from '@/lib/api'
import { useAuth } from '@/providers/auth-provider'
import type { AdminUser, UserRole, PaginationMeta, AdminMCPServer, AdminA2AServer, UpdateUserProfileParams, Session, SessionFile, AdminAssetImpact } from '@/lib/api/types'
import { deferTask } from '@/lib/defer'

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
type FilterOption = { value: string; label: string }

const ROLE_LABELS: Record<UserRole, string> = {
  super_admin: '超级管理员',
  admin: '平台管理员',
  user: '普通用户',
}

const ROLE_FILTER_OPTIONS: { value: UserRole | 'all'; label: string }[] = [
  { value: 'all', label: '全部角色' },
  { value: 'super_admin', label: '超级管理员' },
  { value: 'admin', label: '平台管理员' },
  { value: 'user', label: '普通用户' },
]

/**
 * 可分配角色选项(仅超管可操作)
 *
 * super_admin 为受保护角色不可分配,故仅提供 admin/user。
 */
const ASSIGNABLE_ROLE_OPTIONS: { value: UserRole; label: string }[] = [
  { value: 'admin', label: '平台管理员' },
  { value: 'user', label: '普通用户' },
]

/** 默认每页数量 */
const DEFAULT_PAGE_SIZE = 20

/**
 * 用户管理视图
 *
 * 表格形式展示用户列表(全量服务端分页+筛选),支持:
 * - 角色筛选(服务端)
 * - 用户名/手机号/显示名搜索(服务端,300ms防抖)
 * - MCP/A2A服务筛选(服务端,仅展示已授权该服务的用户)
 * - 角色编辑(下拉选择/编辑弹窗,仅超管可操作;超管账户受保护不可修改)
 * - 启用/禁用切换(超管账户不可禁用;当前登录账户不可禁用自己)
 * - 删除用户(仅超管可操作,超管账户不可删除)
 * - 查看MCP/A2A授权数量,点击MCP列仅配置MCP权限,点击A2A列仅配置A2A权限
 * - 查看用户全部会话(超管专属,只读列表: 状态/最新消息/未读/自动化标识)
 */
export function UserManagement({ mcpServers, a2aServers }: { mcpServers: AdminMCPServer[]; a2aServers: AdminA2AServer[] }) {
  /** 当前登录用户: 用于超管判定与「不能操作自己」校验 */
  const { user: currentUser, isSuperAdmin } = useAuth()
  /** 平台管理员视角: 仅管理其绑定平台MCP下的授权用户与密钥 */
  const isPlatformAdmin = currentUser?.role === 'admin'
  const [users, setUsers] = useState<AdminUser[]>([])
  const [loading, setLoading] = useState(true)
  const [roleFilter, setRoleFilter] = useState<UserRole | 'all'>('all')
  /** 搜索输入(即时更新,用于受控输入框) */
  const [searchInput, setSearchInput] = useState('')
  /** 搜索查询(防抖后的值,用于API请求) */
  const [searchQuery, setSearchQuery] = useState('')
  const [page, setPage] = useState(1)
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
    const seq = ++fetchSeqRef.current
    try {
      setLoading(true)
      const data = await adminApi.listUsers({
        page: targetPage,
        page_size: DEFAULT_PAGE_SIZE,
        mcp_server: mcp || undefined,
        a2a_server: a2a || undefined,
        role: role || undefined,
        search: search || undefined,
      })
      if (seq !== fetchSeqRef.current) return // 过期响应丢弃(已有更新的请求在途/落地)
      setUsers(data.users || [])
      setPagination(data.pagination || null)
    } catch {
      if (seq === fetchSeqRef.current) toast.error('加载用户列表失败')
    } finally {
      if (seq === fetchSeqRef.current) setLoading(false)
    }
  }, [])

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
    const role = roleFilter === 'all' ? undefined : roleFilter
    deferTask(() => fetchUsers(1, mcpFilter, a2aFilter, role, searchQuery || undefined))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mcpFilter, a2aFilter, roleFilter, searchQuery])

  /** 使用当前筛选条件刷新当前页(供增删改操作后调用) */
  const refreshCurrentPage = useCallback(() => {
    const f = filtersRef.current
    const role = f.roleFilter === 'all' ? undefined : f.roleFilter
    fetchUsers(page, f.mcpFilter, f.a2aFilter, role, f.searchQuery || undefined)
  }, [page, fetchUsers])

  const handlePageChange = (newPage: number) => {
    if (loading) return
    const totalPages = pagination?.total_pages ?? 1
    if (newPage < 1 || newPage > totalPages) return
    setPage(newPage)
    const f = filtersRef.current
    const role = f.roleFilter === 'all' ? undefined : f.roleFilter
    fetchUsers(newPage, f.mcpFilter, f.a2aFilter, role, f.searchQuery || undefined)
  }

  const handleUpdateRole = async (user: AdminUser, role: UserRole) => {
    if (user.role === role) return
    try {
      await adminApi.updateUserRole(user.user_id, role)
      toast.success(
        role === 'admin'
          ? `已将「${user.username}」设置为平台管理员,可在编辑中绑定管理平台`
          : `已将「${user.username}」角色设置为${ROLE_LABELS[role]}`,
      )
      refreshCurrentPage()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '更新角色失败')
    }
  }

  const handleToggleStatus = async (user: AdminUser) => {
    try {
      await adminApi.updateUserStatus(user.user_id, !user.is_active)
      toast.success(`已${user.is_active ? '禁用' : '启用'}「${user.username}」`)
      refreshCurrentPage()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '操作失败')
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
        result.bots_archived_transferred > 0 && `Bot ${result.bots_archived_transferred} 个已归档转交`,
        result.mcp_servers_disabled_transferred > 0
          && `自建MCP ${result.mcp_servers_disabled_transferred} 个已停用转交`,
        result.a2a_servers_disabled_transferred > 0
          && `自建A2A ${result.a2a_servers_disabled_transferred} 个已停用转交`,
        result.skills_archived > 0 && `个人技能 ${result.skills_archived} 个已归档`,
        result.inbound_clients_revoked > 0
          && `入站凭证 ${result.inbound_clients_revoked} 个已吊销`,
      ].filter(Boolean)
      toast.success(disposed.length > 0 ? `删除成功，已处置：${disposed.join('；')}` : '删除成功')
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
      toast.error(err instanceof Error ? err.message : '删除失败')
    } finally {
      setDeleting(false)
      setDeleteTarget(null)
    }
  }

  const handlePermissionSaved = () => {
    refreshCurrentPage()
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
          {ROLE_LABELS[role]}
        </Badge>
      )
    }
    if (role === 'admin') {
      return (
        <Badge variant="secondary" className="bg-blue-50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800">
          <Shield className="h-3 w-3 mr-1" />
          {ROLE_LABELS[role]}
        </Badge>
      )
    }
    return (
      <Badge variant="outline">
        <UserIcon className="h-3 w-3 mr-1" />
        {ROLE_LABELS[role]}
      </Badge>
    )
  }

  const totalPages = pagination?.total_pages ?? 1
  const total = pagination?.total ?? 0

  /** 用户列表滚动容器: 仅表格区域滚动, 分页固定在底部 */
  const listScrollRef = useRef<HTMLDivElement>(null)

  // 切换页码后回到列表顶部, 避免停在上页的滚动位置
  useEffect(() => {
    listScrollRef.current?.scrollTo({ top: 0 })
  }, [page])

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      {/* 工具栏: 搜索 + 角色筛选 + MCP/A2A筛选 */}
      <div className="flex shrink-0 items-center gap-3 flex-wrap">
        <div className="relative flex-1 min-w-[200px] max-w-xs">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder="搜索用户名/手机号..."
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            className="pl-8"
          />
        </div>
        {/* 角色筛选(服务端,平台管理员视角隐藏——仅见其平台授权用户) */}
        {!isPlatformAdmin && (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm" className="cursor-pointer focus-visible:ring-0">
              {ROLE_FILTER_OPTIONS.find((o) => o.value === roleFilter)?.label}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start">
            {ROLE_FILTER_OPTIONS.map((opt) => (
              <DropdownMenuItem
                key={opt.value}
                onClick={() => setRoleFilter(opt.value)}
                className="cursor-pointer"
              >
                {opt.label}
              </DropdownMenuItem>
            ))}
            </DropdownMenuContent>
        </DropdownMenu>
        )}
        {/* MCP服务筛选(服务端,平台管理员视角隐藏——管理域已固定) */}
        {!isPlatformAdmin && (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm" className="cursor-pointer focus-visible:ring-0">
              {mcpFilter
                ? mcpOptions.find((o) => o.value === mcpFilter)?.label || 'MCP筛选'
                : '全部MCP'}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start">
            <DropdownMenuItem
              onClick={() => setMcpFilter('')}
              className="cursor-pointer"
            >
              全部MCP
            </DropdownMenuItem>
            {mcpOptions.length === 0 ? (
              <DropdownMenuItem disabled>暂无平台MCP服务</DropdownMenuItem>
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
        {/* A2A服务筛选(服务端,平台管理员视角隐藏——不管理A2A) */}
        {!isPlatformAdmin && (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm" className="cursor-pointer focus-visible:ring-0">
              {a2aFilter
                ? a2aOptions.find((o) => o.value === a2aFilter)?.label || 'A2A筛选'
                : '全部A2A'}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start">
            <DropdownMenuItem
              onClick={() => setA2aFilter('')}
              className="cursor-pointer"
            >
              全部A2A
            </DropdownMenuItem>
            {a2aOptions.length === 0 ? (
              <DropdownMenuItem disabled>暂无平台A2A服务</DropdownMenuItem>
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
        {/* 平台管理员视角: 提示当前管理域 */}
        {isPlatformAdmin && (
          <Badge variant="secondary" className="bg-blue-50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800">
            <Shield className="h-3 w-3 mr-1" />
            管理平台: {currentUser?.managed_mcp_server || '未绑定'}
          </Badge>
        )}
        <span className="text-sm text-muted-foreground ml-auto">
          {loading ? '加载中...' : `共 ${total} 个用户`}
        </span>
      </div>

      {/* 用户列表 */}
      {users.length === 0 && !loading ? (
        <div className="flex-1 text-center py-16 text-muted-foreground">
          <p>暂无用户</p>
        </div>
      ) : (
        <div ref={listScrollRef} className="min-h-0 flex-1 overflow-y-auto">
          <div className="rounded-lg border overflow-x-auto">
          {/* 表头 */}
          <div className="grid grid-cols-[2fr_1.5fr_1.5fr_1fr_0.8fr_0.8fr_1fr_1.3fr] gap-3 px-4 py-2.5 bg-muted/50 text-xs font-medium text-muted-foreground border-b min-w-[920px]">
            <span>用户名</span>
            <span>手机号</span>
            <span>角色</span>
            <span>状态</span>
            <span className="text-center">MCP</span>
            <span className="text-center">A2A</span>
            <span>创建时间</span>
            <span className="text-right">操作</span>
          </div>
          {/* 表体 */}
          {users.map((user) => {
            const isProtectedUser = user.role === 'super_admin'
            /** 超管/管理员默认拥有全部平台权限: MCP/A2A列展示「全部」 */
            const isPrivilegedRole = isProtectedUser || user.role === 'admin'
            /** 是否为当前登录账户: 管理员不可禁用自己 */
            const isSelf = currentUser?.user_id === user.user_id
            const mcpCount = user.mcp_count ?? 0
            const a2aCount = user.a2a_count ?? 0
            return (
              <div
                key={user.user_id}
                className="grid grid-cols-[2fr_1.5fr_1.5fr_1fr_0.8fr_0.8fr_1fr_1.3fr] gap-3 px-4 py-3 items-center border-b last:border-b-0 hover:bg-muted/30 transition-colors min-w-[920px]"
              >
                {/* 用户名 */}
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-sm truncate">{user.username}</span>
                    {isProtectedUser && (
                      <span className="text-xs text-muted-foreground">(受保护)</span>
                    )}
                  </div>
                  {user.display_name && (
                    <span className="text-xs text-muted-foreground truncate block">
                      {user.display_name}
                    </span>
                  )}
                </div>
                {/* 手机号 */}
                <span className="text-sm text-muted-foreground">{user.phone || '-'}</span>
                {/* 角色(仅超管可编辑,受保护账户只读;平台管理员附加显示管理域) */}
                <div>
                  {isSuperAdmin && !isProtectedUser ? (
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
                            {opt.label}
                          </DropdownMenuItem>
                        ))}
                      </DropdownMenuContent>
                    </DropdownMenu>
                  ) : (
                    renderRoleBadge(user.role)
                  )}
                  {user.role === 'admin' && user.managed_mcp_server && (
                    <span className="text-xs text-muted-foreground block truncate" title={user.managed_mcp_server}>
                      · {user.managed_mcp_server}
                    </span>
                  )}
                </div>
                {/* 状态(超管账户受保护不可禁用;管理员不可禁用自己;平台管理员只读) */}
                <div className="flex items-center gap-2">
                  <Switch
                    checked={user.is_active}
                    onCheckedChange={() => handleToggleStatus(user)}
                    disabled={isProtectedUser || isSelf || isPlatformAdmin}
                    title={isSelf ? '不能禁用自己的账户' : isPlatformAdmin ? '仅超级管理员可启停用户' : undefined}
                    className="data-[state=checked]:bg-green-600 dark:data-[state=checked]:bg-green-500"
                  />
                  <span className={`text-xs ${user.is_active ? 'text-green-600 dark:text-green-400' : 'text-muted-foreground'}`}>
                    {isSelf ? '当前账户' : user.is_active ? '启用' : '禁用'}
                  </span>
                </div>
                {/* MCP授权数(点击管理MCP授权与个人密钥;特权角色同样需配置密钥) */}
                <div className="text-center">
                  <button
                    onClick={() => setPermDialog({ open: true, user, mode: 'mcp' })}
                    className="text-xs text-primary hover:underline cursor-pointer"
                    title="点击管理MCP权限与个人密钥"
                  >
                    {mcpCount}
                  </button>
                </div>
                {/* A2A授权数(点击仅配置A2A权限;平台管理员只读) */}
                <div className="text-center">
                  {isPlatformAdmin ? (
                    <span className="text-xs text-muted-foreground" title="仅超级管理员可配置A2A权限">
                      {isPrivilegedRole ? '全部' : a2aCount}
                    </span>
                  ) : (
                    <button
                      onClick={() => setPermDialog({ open: true, user, mode: 'a2a' })}
                      className="text-xs text-primary hover:underline cursor-pointer"
                      title="点击管理A2A权限"
                    >
                      {isPrivilegedRole ? '全部' : a2aCount}
                    </button>
                  )}
                </div>
                {/* 创建时间 */}
                <span className="text-xs text-muted-foreground">
                  {user.created_at ? new Date(user.created_at).toLocaleDateString('zh-CN') : '-'}
                </span>
                {/* 操作(平台管理员可查看会话/管理密钥;编辑/删除仅超管) */}
                <div className="flex justify-end gap-1">
                  {isPlatformAdmin ? (
                    <>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 cursor-pointer text-muted-foreground hover:text-primary"
                        onClick={() => handleSessionsClick(user)}
                        title="查看会话(本平台用户)"
                      >
                        <MessageSquare className="h-4 w-4" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 cursor-pointer text-muted-foreground hover:text-primary"
                        onClick={() => setPermDialog({ open: true, user, mode: 'mcp' })}
                        title="管理平台密钥"
                      >
                        <KeyRound className="h-4 w-4" />
                      </Button>
                    </>
                  ) : (
                    <>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 cursor-pointer text-muted-foreground hover:text-primary"
                        onClick={() => handleSessionsClick(user)}
                        title="查看会话"
                      >
                        <MessageSquare className="h-4 w-4" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 cursor-pointer text-muted-foreground hover:text-primary"
                        onClick={() => handleEditClick(user)}
                        title="编辑基本信息"
                      >
                        <Pencil className="h-4 w-4" />
                      </Button>
                      {isSuperAdmin && !isProtectedUser && (
                        <Button
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8 cursor-pointer text-destructive hover:text-destructive"
                          onClick={() => handleDeleteClick(user)}
                        >
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      )}
                    </>
                  )}
                </div>
              </div>
            )
          })}
          </div>
        </div>
      )}

      {/* 分页控件固定在列表底部: 不随表格行数与滚动位置移动 */}
      <div className="flex shrink-0 items-center justify-center gap-4 border-t pt-3">
        {totalPages > 1 && (
          <Button
            variant="outline"
            size="sm"
            className="cursor-pointer"
            disabled={loading || page <= 1}
            onClick={() => handlePageChange(page - 1)}
          >
            <ChevronLeft className="h-4 w-4" />
            上一页
          </Button>
        )}
        <span className="text-sm text-muted-foreground">
          第 {page} / {totalPages} 页 (共 {total} 条)
        </span>
        {totalPages > 1 && (
          <Button
            variant="outline"
            size="sm"
            className="cursor-pointer"
            disabled={loading || page >= totalPages}
            onClick={() => handlePageChange(page + 1)}
          >
            下一页
            <ChevronRight className="h-4 w-4" />
          </Button>
        )}
      </div>

      {/* 用户级权限绑定弹窗(平台管理员传入管理域进入受限模式) */}
      <UserPermissionDialog
        open={permDialog.open}
        onOpenChange={(open) => setPermDialog({ open, user: permDialog.user, mode: permDialog.mode })}
        user={permDialog.user}
        mode={permDialog.mode}
        scopeServer={isPlatformAdmin ? currentUser?.managed_mcp_server : null}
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
          确定删除用户「{deleteTarget?.username}」吗? 此操作不可撤销。
          {deleteImpact && deleteImpact.disposition.length > 0 && (
            <>
              <span className="mt-2 block text-destructive">
                资产将按下列方式处置（归档/停用/吊销，不物理删除数据）：
              </span>
              <ul className="mt-1 space-y-1 text-xs">
                {deleteImpact.disposition.map((item) => (
                  <li key={item.asset_type} className="flex items-center justify-between gap-2">
                    <span>
                      {item.label} × {item.total}
                      {item.detail ? `（${item.detail}）` : ''}
                    </span>
                    <Badge variant="outline">{item.action_label}</Badge>
                  </li>
                ))}
              </ul>
            </>
          )}
          {deleteImpact && hasDeleteImpact(deleteImpact) && !deleteArchiveAssets && (
            <span className="mt-2 block">
              需勾选“归档并转交全部资产”，或先自行转移/吊销对应资产后再删除。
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
                className="mt-0.5 accent-red-600"
                checked={deleteArchiveAssets}
                onChange={(event) => setDeleteArchiveAssets(event.target.checked)}
              />
              <span>
                <span className="font-medium">归档并转交全部资产（推荐）</span>
                <span className="mt-0.5 block text-xs text-muted-foreground">
                  Bot 归档、自建 MCP/A2A 停用、个人技能归档、入站凭证吊销，均转交超管留档，可恢复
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
                      className="mt-0.5 accent-red-600"
                      checked={deleteForcePublic}
                      onChange={(event) => setDeleteForcePublic(event.target.checked)}
                    />
                    <span>
                      放行公开 Bot（{deleteImpact.bots.public} 个）：仅处置公开 Bot，私有资产仍需转移
                    </span>
                  </label>
                )}
                {deleteImpact.inbound_clients.active_last_30d > 0 && (
                  <label className="flex cursor-pointer items-start gap-2">
                    <input
                      type="checkbox"
                      className="mt-0.5 accent-red-600"
                      checked={deleteRevokeInbound}
                      onChange={(event) => setDeleteRevokeInbound(event.target.checked)}
                    />
                    <span>
                      吊销近30天活跃入站凭证（{deleteImpact.inbound_clients.active_last_30d} 个）：吊销后客户端需重新授权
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
        canEditRole={isSuperAdmin}
        platformOptions={mcpOptions}
        onSuccess={handleProfileUpdated}
      />

      {/* 查看用户会话弹窗 */}
      <UserSessionsDialog
        open={sessionsTarget !== null}
        onOpenChange={(open) => !open && setSessionsTarget(null)}
        user={sessionsTarget}
      />
    </div>
  )
}

// ==================== 用户级权限绑定弹窗 ====================

type UserPermissionDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  user: AdminUser | null
  /** 权限类型: mcp=仅MCP权限, a2a=仅A2A权限 */
  mode: 'mcp' | 'a2a'
  /** 平台管理员管理域(其绑定的平台MCP服务名): 非空时进入受限模式,仅管理该服务密钥 */
  scopeServer?: string | null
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
 * - scopeServer受限模式(平台管理员): 仅展示其绑定平台服务,勾选锁定为当前授权态,
 *   只可更新该服务个人密钥(后端同样按管理域收敛)
 */
function UserPermissionDialog({ open, onOpenChange, user, mode, scopeServer, onSuccess }: UserPermissionDialogProps) {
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
  /** 受限模式: 平台管理员仅管理其绑定平台服务 */
  const scoped = mode === 'mcp' && !!scopeServer
  const modeLabel = mode === 'mcp' ? (scoped ? '平台密钥' : 'MCP') : 'A2A'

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
            .filter((s) => !scopeServer || s.server_name === scopeServer)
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
      toast.error(`加载${modeLabel}权限数据失败`)
    } finally {
      setLoading(false)
    }
  }, [user, mode, modeLabel, scopeServer])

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
      toast.success(`已更新「${user.username}」的平台${modeLabel}权限`)
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存权限失败')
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
          <DialogTitle>{modeLabel}管理 - {user?.username}</DialogTitle>
          <DialogDescription>
            {scoped
              ? `更新该用户在「${scopeServer}」平台的个人MCP密钥。服务授权由超级管理员分配。`
              : mode === 'mcp'
                ? `为该用户分配平台MCP服务并配置个人密钥${isPrivilegedUser ? '(特权角色运行时默认全量可用,此处授权用于密钥注入管理)' : ''}。系统类服务默认全量可用,无需配置。`
                : '为该用户分配可使用的平台A2A服务。系统类服务默认全量可用,无需配置。'}
          </DialogDescription>
        </DialogHeader>

        {isPrivileged ? (
          <div className="py-6 text-center text-sm text-muted-foreground">
            <ShieldCheck className="h-8 w-8 mx-auto mb-2 text-primary" />
            {user?.role === 'super_admin' ? '超级管理员' : '平台管理员'}默认拥有全部权限,无需单独授权。
          </div>
        ) : loading ? (
          <div className="py-8 text-center text-sm text-muted-foreground">
            <Loader2 className="h-5 w-5 mx-auto mb-2 animate-spin" />
            加载中...
          </div>
        ) : allList.length === 0 ? (
          <div className="py-6 text-center text-sm text-muted-foreground">
            {scoped
              ? `未找到平台服务「${scopeServer}」,请联系超级管理员确认配置`
              : `暂无可授权的平台${mode === 'mcp' ? 'MCP' : 'A2A'}服务`}
          </div>
        ) : scoped && !selectedMcp.has(scopeServer!) ? (
          <div className="py-6 text-center text-sm text-muted-foreground">
            该用户尚未授权平台服务「{scopeServer}」,请先由超级管理员分配授权后再配置密钥。
          </div>
        ) : (
          <div className="space-y-2">
            {/* 搜索框 + 全选/取消全选(受限模式隐藏——管理域已固定为单一服务) */}
            {!scoped && (
            <div className="flex items-center gap-2">
              <div className="relative flex-1">
                <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                <Input
                  placeholder={`搜索${modeLabel}服务...`}
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="pl-8 h-8 text-sm"
                />
              </div>
              <Button
                variant="outline"
                size="sm"
                className="h-8 cursor-pointer text-xs flex-shrink-0"
                onClick={() => handleSelectAll(true)}
                disabled={currentList.length === 0}
              >
                全选
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="h-8 cursor-pointer text-xs flex-shrink-0"
                onClick={() => handleSelectAll(false)}
                disabled={currentList.length === 0}
              >
                清空
              </Button>
            </div>
            )}
            {/* 已选统计(受限模式提示密钥语义) */}
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>
                {scoped
                  ? '勾选状态由超级管理员分配的授权决定,此处仅更新个人密钥'
                  : `已选 ${currentSelected.size} / ${allList.length} 个服务${query ? ` (显示 ${currentList.length} 条结果)` : ''}`}
              </span>
            </div>
            {/* 服务列表(可滚动) */}
            <div className="space-y-1 max-h-[350px] overflow-y-auto">
              {currentList.length === 0 ? (
                <p className="text-xs text-muted-foreground py-4 text-center">
                  未找到匹配的{modeLabel}服务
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
                          scoped ? '' : 'cursor-pointer '
                        }${
                          isSelected ? 'bg-primary/5 border-primary/30' : 'hover:bg-muted/30'
                        }`}
                        onClick={scoped ? undefined : () => mode === 'mcp' ? handleToggleMcp(key) : handleToggleA2a(key)}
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
                                  ? '密钥已填写(待保存)'
                                  : '密钥将清除'
                                : isConfigured
                                  ? '密钥已配置'
                                  : '密钥未配置'}
                            </span>
                          )}
                        </div>
                        <Switch
                          checked={isSelected}
                          onCheckedChange={() => mode === 'mcp' ? handleToggleMcp(key) : handleToggleA2a(key)}
                          onClick={(e) => e.stopPropagation()}
                          disabled={scoped}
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
                            placeholder={scoped ? '粘贴该用户的个人MCP密钥(留空保持现状)' : '粘贴该用户在此服务的个人MCP密钥(留空保持现状)'}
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
                              清除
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
            取消
          </Button>
          <Button onClick={handleSubmit} disabled={submitting || loading || isPrivileged}>
            {submitting ? '保存中...' : '保存'}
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
  /** 当前登录用户是否为超级管理员: 仅超管可修改角色 */
  canEditRole: boolean
  /** 平台MCP服务选项(角色=平台管理员时选择管理域用) */
  platformOptions: FilterOption[]
  onSuccess: () => void
}>

/** 手机号校验: 11位数字(允许为空) */
const PHONE_REGEX = /^1[3-9]\d{9}$/
/** 邮箱校验(基础格式,允许为空) */
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/**
 * 编辑用户信息弹窗
 *
 * 可编辑字段: 角色 / 管理平台(角色=平台管理员时) / 显示名称 / 手机号 / 邮箱 / 头像URL。
 * - 打开时以用户当前信息预填
 * - 仅提交发生变化的字段(部分更新)
 * - 角色与管理平台仅超级管理员可修改,且 super_admin 为受保护角色不可变更
 */
function EditUserProfileDialog({ open, onOpenChange, user, canEditRole, platformOptions, onSuccess }: EditUserProfileDialogProps) {
  const [role, setRole] = useState<UserRole>('user')
  /** 平台管理员绑定的管理平台服务名(''=未绑定) */
  const [managedScope, setManagedScope] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [phone, setPhone] = useState('')
  const [email, setEmail] = useState('')
  const [avatar, setAvatar] = useState('')
  /** 新登录密码(留空=不修改; 仅超管可见可填) */
  const [newPassword, setNewPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [errors, setErrors] = useState<{ phone?: string; email?: string; password?: string }>({})

  /** 目标账户是否为受保护的超管: 其角色不可修改 */
  const targetIsSuperAdmin = user?.role === 'super_admin'
  /** 是否允许修改角色(超管且目标非受保护账户) */
  const roleEditable = canEditRole && !targetIsSuperAdmin

  // 打开时以用户当前信息预填表单: 渲染期比较上一次的入参, 不用 effect 同步
  // 初值为 undefined 哨兵: 首次渲染也执行一次填充, 与改造前 effect 挂载即运行一致
  const [prevOpen, setPrevOpen] = useState<boolean | undefined>(undefined)
  const [prevUser, setPrevUser] = useState<AdminUser | null | undefined>(undefined)
  if (open !== prevOpen || user !== prevUser) {
    setPrevOpen(open)
    setPrevUser(user)
    if (open && user) {
      setRole(user.role)
      setManagedScope(user.managed_mcp_server || '')
      setDisplayName(user.display_name || '')
      setPhone(user.phone || '')
      setEmail(user.email || '')
      setAvatar(user.avatar || '')
      setNewPassword('')
      setErrors({})
    }
  }

  /** 字段校验(手机号/邮箱格式,密码长度,允许为空) */
  const validate = (): boolean => {
    const next: { phone?: string; email?: string; password?: string } = {}
    if (phone && !PHONE_REGEX.test(phone)) {
      next.phone = '手机号格式不正确(应为11位数字)'
    }
    if (email && !EMAIL_REGEX.test(email)) {
      next.email = '邮箱格式不正确'
    }
    if (newPassword && newPassword.length < 8) {
      next.password = '密码至少需要 8 位'
    }
    setErrors(next)
    return Object.keys(next).length === 0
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

    // 角色变更(仅超管可提交,角色有独立端点)
    const roleChanged = roleEditable && role !== user.role
    // 管理平台变更(目标保持平台管理员,仅调整绑定服务)
    const scopeChanged = roleEditable && role === 'admin'
      && managedScope !== (user.managed_mcp_server || '')
    // 登录密码变更(留空表示不修改)
    const passwordChanged = canEditRole && newPassword.length > 0

    // 无任何变化时直接关闭
    if (Object.keys(params).length === 0 && !roleChanged && !scopeChanged && !passwordChanged) {
      toast.info('未检测到变更')
      onOpenChange(false)
      return
    }

    setSubmitting(true)
    try {
      if (roleChanged || scopeChanged) {
        // role=admin且选定管理平台时携带绑定;其余情形(含role=user)清除绑定
        await adminApi.updateUserRole(
          user.user_id, role,
          role === 'admin' && managedScope ? managedScope : undefined,
        )
      }
      if (Object.keys(params).length > 0) {
        await adminApi.updateUserProfile(user.user_id, params)
      }
      if (passwordChanged) {
        await adminApi.setUserPassword(user.user_id, newPassword)
      }
      toast.success(
        passwordChanged
          ? `已更新「${user.username}」的用户信息与登录密码`
          : `已更新「${user.username}」的用户信息`,
      )
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '更新用户信息失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>编辑用户信息 - {user?.username}</DialogTitle>
          <DialogDescription>
            {canEditRole
              ? '修改用户的角色、显示名称、手机号、邮箱、头像和登录密码。仅提交发生变化的字段。'
              : '修改用户的显示名称、手机号、邮箱、头像。仅提交发生变化的字段。'}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-2">
          {/* 角色(仅超级管理员可修改,受保护账户只读) */}
          <div className="space-y-1.5">
            <Label>角色</Label>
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
                      {ROLE_LABELS[role]}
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
                      {opt.label}
                    </DropdownMenuItem>
                  ))}
                </DropdownMenuContent>
              </DropdownMenu>
            ) : (
              <div className="flex items-center gap-2">
                <Badge variant="secondary" className="font-normal">
                  {ROLE_LABELS[role]}
                </Badge>
                <span className="text-xs text-muted-foreground">
                  {targetIsSuperAdmin ? '受保护角色,不可修改' : '仅超级管理员可修改'}
                </span>
              </div>
            )}
          </div>
          {/* 管理平台(角色=平台管理员且可编辑角色时选择绑定服务) */}
          {roleEditable && role === 'admin' && (
            <div className="space-y-1.5">
              <Label>管理平台</Label>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    variant="outline"
                    className="w-full justify-between cursor-pointer focus-visible:ring-0 font-normal"
                  >
                    <span className="flex items-center gap-2">
                      <Shield className="h-4 w-4" />
                      {managedScope
                        ? platformOptions.find((o) => o.value === managedScope)?.label || managedScope
                        : '未绑定(无管理域)'}
                    </span>
                    <ChevronDown className="h-4 w-4 opacity-50" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent
                  align="start"
                  className="w-[var(--radix-dropdown-menu-trigger-width)]"
                >
                  <DropdownMenuItem
                    onClick={() => setManagedScope('')}
                    className="cursor-pointer"
                  >
                    未绑定(无管理域)
                  </DropdownMenuItem>
                  {platformOptions.length === 0 ? (
                    <DropdownMenuItem disabled>暂无平台MCP服务</DropdownMenuItem>
                  ) : (
                    platformOptions.map((opt) => (
                      <DropdownMenuItem
                        key={opt.value}
                        onClick={() => setManagedScope(opt.value)}
                        className="cursor-pointer"
                      >
                        {opt.label}
                      </DropdownMenuItem>
                    ))
                  )}
                </DropdownMenuContent>
              </DropdownMenu>
              <p className="text-xs text-muted-foreground">
                平台管理员仅可查看该平台授权用户并更新其个人MCP密钥
              </p>
            </div>
          )}
          {/* 显示名称 */}
          <div className="space-y-1.5">
            <Label htmlFor="profile-display-name">显示名称</Label>
            <Input
              id="profile-display-name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="请输入显示名称"
              maxLength={64}
            />
          </div>
          {/* 手机号 */}
          <div className="space-y-1.5">
            <Label htmlFor="profile-phone">手机号</Label>
            <Input
              id="profile-phone"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="请输入手机号"
              maxLength={20}
            />
            {errors.phone && (
              <p className="text-xs text-destructive">{errors.phone}</p>
            )}
          </div>
          {/* 邮箱 */}
          <div className="space-y-1.5">
            <Label htmlFor="profile-email">邮箱</Label>
            <Input
              id="profile-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="请输入邮箱"
              maxLength={128}
            />
            {errors.email && (
              <p className="text-xs text-destructive">{errors.email}</p>
            )}
          </div>
          {/* 头像URL */}
          <div className="space-y-1.5">
            <Label htmlFor="profile-avatar">头像URL</Label>
            <Input
              id="profile-avatar"
              value={avatar}
              onChange={(e) => setAvatar(e.target.value)}
              placeholder="请输入头像URL"
              maxLength={512}
            />
          </div>
          {/* 登录密码(仅超管可设置,留空不修改) */}
          {canEditRole && (
            <div className="space-y-1.5 border-t border-border pt-4">
              <Label htmlFor="profile-password">登录密码</Label>
              <div className="relative">
                <KeyRound className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  id="profile-password"
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="留空则不修改，至少 8 位"
                  autoComplete="new-password"
                  maxLength={64}
                  className="pl-10"
                />
              </div>
              {errors.password ? (
                <p className="text-xs text-destructive">{errors.password}</p>
              ) : (
                <p className="text-xs text-muted-foreground">
                  设置后可使用「手机号 + 密码」登录，留空保持原密码不变
                </p>
              )}
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={submitting}>
            取消
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting ? '保存中...' : '保存'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

// ==================== 查看用户会话弹窗 ====================

/** 会话状态标签与样式映射(pending/running/waiting/completed四态) */
export const SESSION_STATUS_META: Record<string, { label: string; className: string }> = {
  pending: { label: '等待任务', className: 'bg-muted text-muted-foreground border-border' },
  running: { label: '运行中', className: 'bg-blue-50 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800' },
  waiting: { label: '等待响应', className: 'bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800' },
  completed: { label: '已完成', className: 'bg-green-50 dark:bg-green-950/40 text-green-700 dark:text-green-300 border-green-200 dark:border-green-800' },
}

/** 未知状态兜底样式 */
const SESSION_STATUS_UNKNOWN = { label: '未知', className: 'bg-muted text-muted-foreground border-border' }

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
      <DialogContent className="sm:max-w-6xl h-[85vh] p-0 gap-0 flex flex-col overflow-hidden">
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
  const { session: detail, files, events, loading, error } = useSessionDetail(session.session_id, true)
  const timeline = useMemo(() => eventsToTimeline(events), [events])
  const planSteps = useMemo(() => getLatestPlanFromEvents(events), [events])
  const meta = SESSION_STATUS_META[detail?.status ?? session.status] || SESSION_STATUS_UNKNOWN
  const title = detail?.title || session.title || '未命名会话'
  const hasSandbox = !!detail?.sandbox_id
  /**
   * 文件去重: 会话文件接口可能同时返回同一物理文件的重复记录
   * (相同 filepath 的多次上传/事件回显), 按 filepath||filename 保留最后一条,
   * 与会话详情页 SessionHeader 的去重口径一致。
   */
  const uniqueFiles = useMemo(() => {
    const byKey = new Map<string, SessionFile>()
    for (const file of files) {
      byKey.set(file.filepath || file.filename, file)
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
          <Badge variant="outline" className={`px-1.5 py-0 text-[11px] flex-shrink-0 ${meta.className}`}>
            {meta.label}
          </Badge>
        </div>
        <DialogDescription>
          只读查看 · 会话 ID <span className="font-mono">{session.session_id}</span>
        </DialogDescription>
      </DialogHeader>

      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        {/* 左侧: 消息时间线 / 聚合复盘(S2审计) */}
        <div className="flex min-h-0 flex-1 flex-col">
          <div className="flex shrink-0 items-center gap-1 border-b px-4 py-2">
            <Button
              size="sm"
              variant={mainTab === 'timeline' ? 'secondary' : 'ghost'}
              onClick={() => setMainTab('timeline')}
              className="cursor-pointer"
            >
              消息时间线
            </Button>
            <Button
              size="sm"
              variant={mainTab === 'replay' ? 'secondary' : 'ghost'}
              onClick={() => setMainTab('replay')}
              className="cursor-pointer"
            >
              聚合复盘
            </Button>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-6 py-4">
          {mainTab === 'replay' ? (
            <ReplayViewPanel sessionId={session.session_id} />
          ) : loading ? (
            <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
              <Loader2 className="mr-2 size-4 animate-spin" />
              加载会话内容...
            </div>
          ) : error ? (
            <div className="flex h-full items-center justify-center text-sm text-destructive">
              {error.message || '加载会话失败'}
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              <PlanPanel steps={planSteps} />
              {timeline.length === 0 ? (
                <p className="py-8 text-center text-sm text-muted-foreground">该会话暂无对话记录</p>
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
              文件{uniqueFiles.length > 0 ? ` (${uniqueFiles.length})` : ''}
            </Button>
            <Button
              size="sm"
              variant={sideTab === 'vnc' ? 'secondary' : 'ghost'}
              onClick={() => {
                setSideTab('vnc')
                setPreviewFile(null)
              }}
            >
              虚拟机
            </Button>
          </div>

          <div className="min-h-0 flex-1">
            {sideTab === 'files' ? (
              previewFile ? (
                <FilePreviewPanel file={previewFile} onClose={() => setPreviewFile(null)} />
              ) : loading ? (
                <div className="flex h-full items-center justify-center text-xs text-muted-foreground">
                  加载文件...
                </div>
              ) : uniqueFiles.length === 0 ? (
                <div className="flex h-full items-center justify-center px-4 text-center text-xs text-muted-foreground">
                  该会话暂无文件
                </div>
              ) : (
                <div className="h-full overflow-y-auto p-3">
                  <div className="flex flex-col gap-1.5">
                    {uniqueFiles.map((file) => (
                      <button
                        key={file.id}
                        type="button"
                        onClick={() => setPreviewFile(sessionFileToAttachment(file))}
                        className="flex w-full items-center gap-2 rounded-md border px-2.5 py-2 text-left transition-colors hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50 cursor-pointer"
                        title={`预览 ${file.filename}`}
                      >
                        <FileText className="size-4 shrink-0 text-muted-foreground" />
                        <span className="min-w-0 flex-1 truncate text-xs">{file.filename}</span>
                        <span className="shrink-0 text-[11px] text-muted-foreground">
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
                该会话没有可用的沙箱环境
              </div>
            )}
          </div>
        </aside>
      </div>

      <DialogFooter className="shrink-0 border-t px-6 py-3 sm:justify-between">
        <span className="text-xs text-muted-foreground">
          只读模式 · 不可发送消息或停止任务
        </span>
        <Button variant="outline" onClick={onClose}>
          关闭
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
      toast.error(err instanceof Error ? err.message : '加载会话列表失败')
      setSessions([])
    } finally {
      setLoading(false)
      setLoaded(true)
    }
  }, [user])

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
            <DialogTitle>用户会话 - {user?.username}</DialogTitle>
            <DialogDescription>
              该用户的全部任务会话(共 {loading && !loaded ? '...' : sessions.length} 个)
            </DialogDescription>
          </DialogHeader>

          {loading ? (
            <div className="py-10 text-center text-sm text-muted-foreground">
              <Loader2 className="h-5 w-5 mx-auto mb-2 animate-spin" />
              加载中...
            </div>
          ) : !loaded ? null : sessions.length === 0 ? (
            <div className="py-10 text-center text-sm text-muted-foreground">
              该用户暂无会话
            </div>
          ) : (
            <div className="space-y-1.5 overflow-y-auto flex-1 pr-1">
              {sessions.map((session) => {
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
                    className="w-full rounded-md border p-2.5 text-left hover:bg-muted/30 hover:border-primary/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50 transition-colors cursor-pointer"
                    title="点击在当前窗口查看会话详情"
                  >
                    <div className="flex items-center gap-2">
                      <Badge variant="outline" className={`px-1.5 py-0 text-[11px] flex-shrink-0 ${meta.className}`}>
                        {meta.label}
                      </Badge>
                      <span className="text-sm font-medium truncate flex-1">
                        {session.title || '未命名会话'}
                      </span>
                      {session.automation_task_type && (
                        <Badge variant="secondary" className="px-1.5 py-0 text-[11px] flex-shrink-0">
                          {session.automation_task_type === 'scheduled' ? '定时任务' : '模板任务'}
                        </Badge>
                      )}
                      {session.unread_message_count > 0 && (
                        <Badge className="px-1.5 py-0 text-[11px] flex-shrink-0">
                          {session.unread_message_count} 未读
                        </Badge>
                      )}
                    </div>
                    {session.latest_message && (
                      <p className="text-xs text-muted-foreground mt-1 truncate">
                        {session.latest_message}
                      </p>
                    )}
                    <div className="flex items-center justify-between mt-1.5">
                      <span className="text-[11px] text-muted-foreground font-mono truncate">
                        {session.session_id}
                      </span>
                      <span className="text-[11px] text-muted-foreground flex-shrink-0 ml-2">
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
              关闭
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
