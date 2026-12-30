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
 * 用户管理表格行
 *
 * 单行展示用户名、手机号、角色、套餐、状态、MCP/A2A 授权数与操作入口；
 * 行内交互（角色修改、启停、权限配置、详情、会话、编辑、删除）全部通过回调
 * 交由用户管理视图处理，本组件只负责展示与权限相关的禁用/隐藏规则。
 */
import type { CSSProperties } from 'react'
import {
  Trash2,
  Shield,
  ShieldCheck,
  User as UserIcon,
  Eye,
  MessageSquare,
  KeyRound,
  Pencil,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useI18n } from '@/i18n/provider'
import type { AdminUser, UserRole } from '@/lib/api/types'
import { cn } from '@/lib/utils'
import { isPlanExemptRole } from '@/lib/plan-exemption'
import { PermissionGate } from './permission-gate'
import { ASSIGNABLE_ROLE_OPTIONS } from './user-profile-dialog'
import { resolveUserPlanLabel } from './user-plan-label'

type RoleLabel = (role: UserRole) => string

type UserRoleBadgeProps = Readonly<{
  role: UserRole
  roleLabel: RoleLabel
}>

function UserRoleBadge({ role, roleLabel }: UserRoleBadgeProps) {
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

type UserRoleCellProps = Readonly<{
  user: AdminUser
  isProtectedUser: boolean
  canWriteUsers: boolean
  roleLabel: RoleLabel
  onRoleChange: (user: AdminUser, role: UserRole) => void
}>

function UserRoleCell({
  user,
  isProtectedUser,
  canWriteUsers,
  roleLabel,
  onRoleChange,
}: UserRoleCellProps) {
  const { t } = useI18n()
  return (
    <td className="px-3 py-3 align-middle">
      {canWriteUsers && !isProtectedUser ? (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button className="cursor-pointer outline-none">
              <UserRoleBadge role={user.role} roleLabel={roleLabel} />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start">
            {ASSIGNABLE_ROLE_OPTIONS.map((opt) => (
              <DropdownMenuItem
                key={opt.value}
                onClick={() => onRoleChange(user, opt.value)}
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
        <UserRoleBadge role={user.role} roleLabel={roleLabel} />
      )}
      {user.org_count ? (
        <span className="mt-1 block whitespace-nowrap text-xs text-muted-foreground">
          {t('admin.users.table.orgCount', { count: user.org_count })}
        </span>
      ) : null}
    </td>
  )
}

type UserPlanCellProps = Readonly<{
  user: AdminUser
}>

function UserPlanCell({ user }: UserPlanCellProps) {
  const { t } = useI18n()
  const planLabel = resolveUserPlanLabel(user, t)
  const planExempt = isPlanExemptRole(user.role)
  return (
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
  )
}

type UserStatusCellProps = Readonly<{
  user: AdminUser
  isProtectedUser: boolean
  isSelf: boolean
  canWriteUsers: boolean
  onToggleStatus: (user: AdminUser) => void
}>

function UserStatusCell({
  user,
  isProtectedUser,
  isSelf,
  canWriteUsers,
  onToggleStatus,
}: UserStatusCellProps) {
  const { t } = useI18n()
  return (
    <td className="whitespace-nowrap px-3 py-3 align-middle">
      <div className="flex items-center gap-2 whitespace-nowrap">
        <Switch
          checked={user.is_active}
          onCheckedChange={() => onToggleStatus(user)}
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
  )
}

type UserActionsCellProps = Readonly<{
  user: AdminUser
  isProtectedUser: boolean
  isSuperAdmin: boolean
  isPlatformAdmin: boolean
  canWriteUsers: boolean
  onOpenDetail: (user: AdminUser) => void
  onOpenSessions: (user: AdminUser) => void
  onOpenPermissions: (user: AdminUser, mode: 'mcp' | 'a2a') => void
  onEditProfile: (user: AdminUser) => void
  onDelete: (user: AdminUser) => void
}>

function UserActionsCell({
  user,
  isProtectedUser,
  isSuperAdmin,
  isPlatformAdmin,
  canWriteUsers,
  onOpenDetail,
  onOpenSessions,
  onOpenPermissions,
  onEditProfile,
  onDelete,
}: UserActionsCellProps) {
  const { t } = useI18n()
  return (
    <td className="py-3 pl-3 pr-4 align-middle">
      <div className="flex items-center justify-end gap-1 whitespace-nowrap">
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8 cursor-pointer text-muted-foreground hover:text-primary"
          onClick={() => onOpenDetail(user)}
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
            onClick={() => onOpenSessions(user)}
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
            onClick={() => onOpenPermissions(user, 'mcp')}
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
            onClick={() => onEditProfile(user)}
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
              onClick={() => onDelete(user)}
              title={t('admin.users.action.deleteUser')}
              aria-label={t('admin.users.action.deleteUser')}
            >
              <Trash2 className="h-4 w-4" />
            </Button>
          )}
        </PermissionGate>
      </div>
    </td>
  )
}

export type UserTableRowProps = Readonly<{
  user: AdminUser
  index: number
  motionEnabled: boolean
  currentUserId?: string
  isSuperAdmin: boolean
  isPlatformAdmin: boolean
  canWriteUsers: boolean
  selected: boolean
  roleLabel: RoleLabel
  onToggleSelected: (userId: string) => void
  onRoleChange: (user: AdminUser, role: UserRole) => void
  onToggleStatus: (user: AdminUser) => void
  onOpenPermissions: (user: AdminUser, mode: 'mcp' | 'a2a') => void
  onOpenDetail: (user: AdminUser) => void
  onOpenSessions: (user: AdminUser) => void
  onEditProfile: (user: AdminUser) => void
  onDelete: (user: AdminUser) => void
}>

export function UserTableRow({
  user,
  index,
  motionEnabled,
  currentUserId,
  isSuperAdmin,
  isPlatformAdmin,
  canWriteUsers,
  selected,
  roleLabel,
  onToggleSelected,
  onRoleChange,
  onToggleStatus,
  onOpenPermissions,
  onOpenDetail,
  onOpenSessions,
  onEditProfile,
  onDelete,
}: UserTableRowProps) {
  const { t } = useI18n()
  const isProtectedUser = user.role === 'super_admin'
  /** 超管/管理员默认拥有全部平台权限: MCP/A2A列展示「全部」 */
  const isPrivilegedRole = isProtectedUser || user.role === 'admin'
  /** 是否为当前登录账户: 管理员不可禁用自己 */
  const isSelf = currentUserId === user.user_id
  const mcpCount = user.mcp_count ?? 0
  const a2aCount = user.a2a_count ?? 0
  return (
    <tr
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
          checked={selected}
          onChange={() => onToggleSelected(user.user_id)}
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
      <UserRoleCell
        user={user}
        isProtectedUser={isProtectedUser}
        canWriteUsers={canWriteUsers}
        roleLabel={roleLabel}
        onRoleChange={onRoleChange}
      />
      {/* 套餐信息（独立列，自适应宽度、不截断不换行） */}
      <UserPlanCell user={user} />
      {/* 状态(超管账户受保护不可禁用;管理员不可禁用自己;写码控制启停) */}
      <UserStatusCell
        user={user}
        isProtectedUser={isProtectedUser}
        isSelf={isSelf}
        canWriteUsers={canWriteUsers}
        onToggleStatus={onToggleStatus}
      />
      {/* MCP授权数(点击管理MCP授权与个人密钥;特权角色同样需配置密钥) */}
      <td className="px-3 py-3 text-center align-middle">
        <button
          onClick={() => onOpenPermissions(user, 'mcp')}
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
            onClick={() => onOpenPermissions(user, 'a2a')}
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
      <UserActionsCell
        user={user}
        isProtectedUser={isProtectedUser}
        isSuperAdmin={isSuperAdmin}
        isPlatformAdmin={isPlatformAdmin}
        canWriteUsers={canWriteUsers}
        onOpenDetail={onOpenDetail}
        onOpenSessions={onOpenSessions}
        onOpenPermissions={onOpenPermissions}
        onEditProfile={onEditProfile}
        onDelete={onDelete}
      />
    </tr>
  )
}
