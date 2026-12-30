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

import { useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Ban, ChevronDown, KeyRound, Shield, User as UserIcon } from 'lucide-react'
import { toast } from 'sonner'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { adminApi } from '@/lib/api'
import type { AdminUser, UpdateUserProfileParams, UserRole } from '@/lib/api/types'
import { isPlanExemptRole } from '@/lib/plan-exemption'
import { resolveUserPlanLabel } from './user-plan-label'

/**
 * 可分配角色选项
 *
 * super_admin 为受保护角色不可分配,故仅提供 admin/user
 */
export const ASSIGNABLE_ROLE_OPTIONS: { value: UserRole; labelKey: MessageKey }[] = [
  { value: 'admin', labelKey: 'admin.users.role.admin' },
  { value: 'user', labelKey: 'admin.users.role.user' },
]

/** 手机号校验: 11位数字(允许为空) */
const PHONE_REGEX = /^1[3-9]\d{9}$/
/** 邮箱校验(基础格式,允许为空) */
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

type ProfileFormErrors = { phone?: string; email?: string; password?: string }

type ProfileFormValues = Readonly<{
  role: UserRole
  displayName: string
  phone: string
  email: string
  avatar: string
  newPassword: string
}>

type ProfileUpdatePlan = Readonly<{
  params: UpdateUserProfileParams
  roleChanged: boolean
  passwordChanged: boolean
  hasChanges: boolean
}>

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

/**
 * 校验用户资料表单字段
 *
 * Args:
 *   values: 待校验的手机号、邮箱与新密码
 *   t: 翻译函数
 *
 * Returns:
 *   字段错误映射，全部通过时为空对象
 */
function validateProfileForm(
  values: Pick<ProfileFormValues, 'phone' | 'email' | 'newPassword'>,
  t: (key: MessageKey) => string,
): ProfileFormErrors {
  const next: ProfileFormErrors = {}
  if (values.phone && !PHONE_REGEX.test(values.phone)) {
    next.phone = t('admin.users.edit.phoneInvalid')
  }
  if (values.email && !EMAIL_REGEX.test(values.email)) {
    next.email = t('admin.users.edit.emailInvalid')
  }
  if (values.newPassword && values.newPassword.length < 8) {
    next.password = t('admin.users.edit.passwordTooShort')
  }
  return next
}

/**
 * 计算本次资料更新需要提交的变更
 *
 * Args:
 *   user: 编辑前的用户记录
 *   values: 当前表单值
 *   options: 角色可编辑状态与写码权限
 *
 * Returns:
 *   变更载荷、角色/密码变更标记与是否存在任何变更
 */
function buildProfileUpdatePlan(
  user: AdminUser,
  values: ProfileFormValues,
  options: { roleEditable: boolean; canEditRole: boolean },
): ProfileUpdatePlan {
  // 仅提交发生变化的字段(部分更新,避免覆盖未修改的数据)
  const params: UpdateUserProfileParams = {}
  if (values.displayName !== (user.display_name || '')) params.display_name = values.displayName
  if (values.phone !== (user.phone || '')) params.phone = values.phone
  if (values.email !== (user.email || '')) params.email = values.email
  if (values.avatar !== (user.avatar || '')) params.avatar = values.avatar

  // 角色变更(需 admin.users.write,角色有独立端点)与登录密码变更(留空表示不修改)
  const roleChanged = options.roleEditable && values.role !== user.role
  const passwordChanged = options.canEditRole && values.newPassword.length > 0
  return {
    params,
    roleChanged,
    passwordChanged,
    hasChanges: Object.keys(params).length > 0 || roleChanged || passwordChanged,
  }
}

/**
 * 编辑资料表单状态：打开时以用户当前信息预填
 *
 * Args:
 *   open: 弹窗是否打开
 *   user: 当前编辑目标
 *
 * Returns:
 *   表单字段、错误、取消套餐弹窗状态及其 setter
 */
function useEditProfileFormState(open: boolean, user: AdminUser | null) {
  const [role, setRole] = useState<UserRole>('user')
  const [displayName, setDisplayName] = useState('')
  const [phone, setPhone] = useState('')
  const [email, setEmail] = useState('')
  const [avatar, setAvatar] = useState('')
  /** 新登录密码(留空=不修改; 仅超管可见可填) */
  const [newPassword, setNewPassword] = useState('')
  const [errors, setErrors] = useState<ProfileFormErrors>({})
  /** 取消套餐二次确认弹窗 */
  const [cancelPlanOpen, setCancelPlanOpen] = useState(false)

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

  return {
    role,
    setRole,
    displayName,
    setDisplayName,
    phone,
    setPhone,
    email,
    setEmail,
    avatar,
    setAvatar,
    newPassword,
    setNewPassword,
    errors,
    setErrors,
    cancelPlanOpen,
    setCancelPlanOpen,
  }
}

/** 编辑弹窗头部说明文案 */
function ProfileDialogDescription({ canEditRole }: { canEditRole: boolean }) {
  const { t } = useI18n()
  return (
    <DialogDescription>
      {canEditRole
        ? t('admin.users.edit.descFull')
        : t('admin.users.edit.descLimited')}
    </DialogDescription>
  )
}

type ProfileRoleFieldProps = Readonly<{
  role: UserRole
  roleEditable: boolean
  targetIsSuperAdmin: boolean
  roleLabel: (role: UserRole) => string
  onRoleChange: (role: UserRole) => void
}>

/**
 * 角色字段：具备写码且目标非受保护账户时可下拉分配
 *
 * Args:
 *   role: 当前表单角色
 *   roleEditable: 是否允许修改角色
 *   targetIsSuperAdmin: 目标是否为受保护超管
 *   roleLabel: 角色展示名解析函数
 *   onRoleChange: 角色变更回调
 */
function ProfileRoleField({
  role,
  roleEditable,
  targetIsSuperAdmin,
  roleLabel,
  onRoleChange,
}: ProfileRoleFieldProps) {
  const { t } = useI18n()
  return (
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
                onClick={() => onRoleChange(opt.value)}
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
  )
}

type ProfilePlanSectionProps = Readonly<{
  planLabel: string | null
  planExempt: boolean
  canCancel: boolean
  onCancelPlan: () => void
}>

/**
 * 套餐信息与取消套餐入口
 *
 * Args:
 *   planLabel: 当前套餐展示名，无套餐时为 null
 *   planExempt: 是否为套餐豁免角色
 *   canCancel: 是否允许触发取消套餐
 *   onCancelPlan: 打开取消套餐二次确认弹窗
 */
function ProfilePlanSection({
  planLabel,
  planExempt,
  canCancel,
  onCancelPlan,
}: ProfilePlanSectionProps) {
  const { t } = useI18n()
  return (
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
            onClick={onCancelPlan}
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
  )
}

type ProfileBasicFieldsProps = Readonly<{
  displayName: string
  onDisplayNameChange: (value: string) => void
  phone: string
  phoneError?: string
  onPhoneChange: (value: string) => void
  email: string
  emailError?: string
  onEmailChange: (value: string) => void
  avatar: string
  onAvatarChange: (value: string) => void
}>

/**
 * 基础资料输入区：显示名称、手机号、邮箱与头像 URL
 *
 * Args:
 *   displayName: 显示名称
 *   onDisplayNameChange: 显示名称变化回调
 *   phone: 手机号
 *   phoneError: 手机号校验错误
 *   onPhoneChange: 手机号变化回调
 *   email: 邮箱
 *   emailError: 邮箱校验错误
 *   onEmailChange: 邮箱变化回调
 *   avatar: 头像 URL
 *   onAvatarChange: 头像 URL 变化回调
 */
function ProfileBasicFields({
  displayName,
  onDisplayNameChange,
  phone,
  phoneError,
  onPhoneChange,
  email,
  emailError,
  onEmailChange,
  avatar,
  onAvatarChange,
}: ProfileBasicFieldsProps) {
  const { t } = useI18n()
  return (
    <>
      {/* 显示名称 */}
      <div className="space-y-1.5">
        <Label htmlFor="profile-display-name">{t('admin.users.edit.displayName')}</Label>
        <Input
          id="profile-display-name"
          value={displayName}
          onChange={(e) => onDisplayNameChange(e.target.value)}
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
          onChange={(e) => onPhoneChange(e.target.value)}
          placeholder={t('admin.users.edit.phonePlaceholder')}
          maxLength={20}
        />
        {phoneError && (
          <p className="text-xs text-destructive">{phoneError}</p>
        )}
      </div>
      {/* 邮箱 */}
      <div className="space-y-1.5">
        <Label htmlFor="profile-email">{t('admin.users.edit.email')}</Label>
        <Input
          id="profile-email"
          type="email"
          value={email}
          onChange={(e) => onEmailChange(e.target.value)}
          placeholder={t('admin.users.edit.emailPlaceholder')}
          maxLength={128}
        />
        {emailError && (
          <p className="text-xs text-destructive">{emailError}</p>
        )}
      </div>
      {/* 头像URL */}
      <div className="space-y-1.5">
        <Label htmlFor="profile-avatar">{t('admin.users.edit.avatar')}</Label>
        <Input
          id="profile-avatar"
          value={avatar}
          onChange={(e) => onAvatarChange(e.target.value)}
          placeholder={t('admin.users.edit.avatarPlaceholder')}
          maxLength={512}
        />
      </div>
    </>
  )
}

type ProfilePasswordFieldProps = Readonly<{
  newPassword: string
  passwordError?: string
  onNewPasswordChange: (value: string) => void
}>

/**
 * 登录密码输入区
 *
 * Args:
 *   newPassword: 新登录密码（留空不修改）
 *   passwordError: 密码校验错误
 *   onNewPasswordChange: 新密码变化回调
 */
function ProfilePasswordField({
  newPassword,
  passwordError,
  onNewPasswordChange,
}: ProfilePasswordFieldProps) {
  const { t } = useI18n()
  return (
    <div className="space-y-1.5 border-t border-border pt-4">
      <Label htmlFor="profile-password">{t('admin.users.edit.password')}</Label>
      <div className="relative">
        <KeyRound className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          id="profile-password"
          type="password"
          value={newPassword}
          onChange={(e) => onNewPasswordChange(e.target.value)}
          placeholder={t('admin.users.edit.passwordPlaceholder')}
          autoComplete="new-password"
          maxLength={64}
          className="pl-10"
        />
      </div>
      {passwordError ? (
        <p className="text-xs text-destructive">{passwordError}</p>
      ) : (
        <p className="text-xs text-muted-foreground">
          {t('admin.users.edit.passwordHint')}
        </p>
      )}
    </div>
  )
}

/**
 * 编辑用户信息弹窗
 *
 * 可编辑字段: 角色 / 显示名称 / 手机号 / 邮箱 / 头像URL；
 * 套餐信息区展示当前套餐并提供「取消套餐」（需 billing.plan.manage）。
 * - 打开时以用户当前信息预填
 * - 仅提交发生变化的字段(部分更新)
 * - 角色需 admin.users.write，且 super_admin 为受保护角色不可变更
 */
export function EditUserProfileDialog({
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
  const {
    role,
    setRole,
    displayName,
    setDisplayName,
    phone,
    setPhone,
    email,
    setEmail,
    avatar,
    setAvatar,
    newPassword,
    setNewPassword,
    errors,
    setErrors,
    cancelPlanOpen,
    setCancelPlanOpen,
  } = useEditProfileFormState(open, user)
  const [submitting, setSubmitting] = useState(false)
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
    const formValues: ProfileFormValues = {
      role,
      displayName,
      phone,
      email,
      avatar,
      newPassword,
    }
    const nextErrors = validateProfileForm(formValues, t)
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    const plan = buildProfileUpdatePlan(user, formValues, { roleEditable, canEditRole })
    // 无任何变化时直接关闭
    if (!plan.hasChanges) {
      toast.info(t('admin.users.edit.noChanges'))
      onOpenChange(false)
      return
    }

    setSubmitting(true)
    try {
      if (plan.roleChanged) {
        await adminApi.updateUserRole(user.user_id, role)
      }
      if (Object.keys(plan.params).length > 0) {
        await adminApi.updateUserProfile(user.user_id, plan.params)
      }
      if (plan.passwordChanged) {
        await adminApi.setUserPassword(user.user_id, newPassword)
      }
      toast.success(t(
        plan.passwordChanged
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
            <ProfileDialogDescription canEditRole={canEditRole} />
          </DialogHeader>

          <div className="space-y-4 py-2">
            {/* 角色(需 admin.users.write,受保护账户只读) */}
            <ProfileRoleField
              role={role}
              roleEditable={roleEditable}
              targetIsSuperAdmin={targetIsSuperAdmin}
              roleLabel={roleLabel}
              onRoleChange={setRole}
            />
            {/* 套餐信息与取消套餐 */}
            <ProfilePlanSection
              planLabel={planLabel}
              planExempt={planExempt}
              canCancel={canCancel}
              onCancelPlan={() => setCancelPlanOpen(true)}
            />
            <ProfileBasicFields
              displayName={displayName}
              onDisplayNameChange={setDisplayName}
              phone={phone}
              phoneError={errors.phone}
              onPhoneChange={setPhone}
              email={email}
              emailError={errors.email}
              onEmailChange={setEmail}
              avatar={avatar}
              onAvatarChange={setAvatar}
            />
            {/* 登录密码(需 admin.users.write,留空不修改) */}
            {canEditRole && (
              <ProfilePasswordField
                newPassword={newPassword}
                passwordError={errors.password}
                onNewPasswordChange={setNewPassword}
              />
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
