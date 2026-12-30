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

import { useState, useCallback, useEffect, useRef, type CSSProperties } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { DataPagination } from '@/components/ui/data-pagination'
import { Label } from '@/components/ui/label'
import { Badge } from '@/components/ui/badge'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { toast } from 'sonner'
import {
  Loader2,
  UserCheck,
  UserX,
} from 'lucide-react'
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
import { useUiFeatures } from '@/hooks/use-ui-features'
import { cn } from '@/lib/utils'
import { adminApi } from '@/lib/api'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type { AdminUser, UserRole, PaginationMeta, AdminMCPServer, AdminA2AServer, Session, AdminPendingDeletionUser } from '@/lib/api/types'
import { deferTask } from '@/lib/ui/defer'
import { runSequential } from '@/lib/utils/batch'
import { downloadCsv, serializeCsv } from '@/lib/identity/csv'
import { useRowSelection } from '@/hooks/use-row-selection'
import { useRefresh } from '@/hooks/use-refresh'
import { BatchActionBar } from './batch-action-bar'
import { CsvImportDialog } from './csv-import-dialog'
import { DeleteUserDialog } from './delete-user-dialog'
import { UserDetailDialog } from './user-detail-dialog'
import { platformRoleName } from './role-label'
import { UserPermissionDialog } from './user-permission-dialog'
import { EditUserProfileDialog } from './user-profile-dialog'
import {
  SESSION_STATUS_META,
  SESSION_STATUS_UNKNOWN,
  UserSessionDetailContent,
} from './user-session-detail-content'
import { parseUserCsvRow, type UserCsvImportValue } from './user-csv-import'
import { UserListToolbar } from './user-list-toolbar'
import {
  UserPendingDeletionSection,
  type PendingDeletionsState,
} from './user-pending-deletion-section'
import { UserTableRow } from './user-table-row'

const ROLE_LABEL_KEYS: Record<UserRole, MessageKey> = {
  super_admin: 'admin.users.role.superAdmin',
  admin: 'admin.users.role.admin',
  user: 'admin.users.role.user',
}

/** 默认每页数量 */
const DEFAULT_PAGE_SIZE = 20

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
  const { t } = useI18n()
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
  /** 编辑用户基本信息弹窗目标(非null时显示弹窗) */
  const [editTarget, setEditTarget] = useState<AdminUser | null>(null)
  /** 查看用户会话弹窗目标(非null时显示弹窗) */
  const [sessionsTarget, setSessionsTarget] = useState<AdminUser | null>(null)
  const [createUserOpen, setCreateUserOpen] = useState(false)
  /** 待注销账户(仅超管可见, 脱敏列表) */
  const [pendingDeletions, setPendingDeletions] = useState<AdminPendingDeletionUser[]>([])
  const [pendingDeletionsState, setPendingDeletionsState] = useState<PendingDeletionsState>('loading')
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

  // 角色显示名来自角色表（平台角色可改名），用户列表随之更新；无读权限时不请求角色列表
  useEffect(() => {
    if (!canReadRoles) return
    let alive = true
    adminApi.listRoles(null, 'platform')
      .then((data) => {
        if (!alive) return
        setPlatformRoleNames(
          Object.fromEntries(data.roles.map((role) => [role.key, role.name])),
        )
      })
      .catch(() => {
        if (alive) setPlatformRoleNames({})
      })
    return () => {
      alive = false
    }
  }, [canReadRoles])

  /** 角色展示名：优先角色表名称（默认英文名按语言本地化），缺失时回退内置文案 */
  const roleLabel = useCallback((role: UserRole) => {
    const stored = canReadRoles ? platformRoleNames[role] : undefined
    return stored ? platformRoleName(t, role, stored) : t(ROLE_LABEL_KEYS[role])
  }, [canReadRoles, platformRoleNames, t])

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

  /** 点击删除按钮,打开确认弹窗(资产影响面由弹窗内预检) */
  const handleDeleteClick = (user: AdminUser) => {
    setDeleteTarget(user)
  }

  /** 删除成功后的列表刷新: 当前页已空时回退到上一页 */
  const handleUserDeleted = () => {
    if (users.length === 1 && page > 1) {
      const newPage = page - 1
      setPage(newPage)
      const f = filtersRef.current
      const role = f.roleFilter === 'all' ? undefined : f.roleFilter
      fetchUsers(newPage, f.mcpFilter, f.a2aFilter, role, f.searchQuery || undefined)
    } else {
      refreshCurrentPage()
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
      <UserListToolbar
        searchInput={searchInput}
        onSearchInputChange={setSearchInput}
        canReadUsers={canReadUsers}
        canWriteUsers={canWriteUsers}
        roleFilter={roleFilter}
        onRoleFilterChange={setRoleFilter}
        roleLabel={roleLabel}
        mcpFilter={mcpFilter}
        onMcpFilterChange={setMcpFilter}
        a2aFilter={a2aFilter}
        onA2aFilterChange={setA2aFilter}
        mcpServers={mcpServers}
        a2aServers={a2aServers}
        onCreateUser={() => setCreateUserOpen(true)}
        onImport={() => {
          importNamesRef.current = new Set()
          setImportOpen(true)
        }}
        onExport={handleExport}
        onRefresh={() => void refresh()}
        refreshing={refreshing}
        loading={loading}
        total={total}
      />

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
        <UserPendingDeletionSection
          pendingDeletions={pendingDeletions}
          state={pendingDeletionsState}
          motionEnabled={motionEnabled}
          onRefresh={() => void loadPendingDeletions()}
          onCancelRequest={setCancelDeletionTarget}
        />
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
            {users.map((user, index) => (
              <UserTableRow
                key={user.user_id}
                user={user}
                index={index}
                motionEnabled={motionEnabled}
                currentUserId={currentUser?.user_id}
                isSuperAdmin={isSuperAdmin}
                isPlatformAdmin={isPlatformAdmin}
                canWriteUsers={canWriteUsers}
                selected={selection.isSelected(user.user_id)}
                roleLabel={roleLabel}
                onToggleSelected={selection.toggle}
                onRoleChange={handleUpdateRole}
                onToggleStatus={handleToggleStatus}
                onOpenPermissions={(target, mode) => setPermDialog({ open: true, user: target, mode })}
                onOpenDetail={setDetailTarget}
                onOpenSessions={handleSessionsClick}
                onEditProfile={handleEditClick}
                onDelete={handleDeleteClick}
              />
            ))}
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

      {/* 删除确认弹窗(资产影响面与处置选项由弹窗内预检和管理) */}
      {deleteTarget && (
        <DeleteUserDialog
          user={deleteTarget}
          onClose={() => setDeleteTarget(null)}
          onDeleted={handleUserDeleted}
        />
      )}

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
      <CsvImportDialog<UserCsvImportValue>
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
        parseRow={(record) => parseUserCsvRow(record, t, importNamesRef.current)}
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

// ==================== 查看用户会话弹窗 ====================

export { SESSION_STATUS_META }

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
