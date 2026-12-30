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
 * 设置-个人主页-注销账号危险区
 *
 * 负责注销影响预览的加载/失败/待注销/可办理四态展示与再验证表单;
 * 状态、请求与确认弹窗仍由 PanelProfile 统一管理, 本模块只渲染对应视图。
 */
import Link from 'next/link'
import { AlertTriangle, Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useI18n } from '@/i18n/provider'
import type {
  AccountDeletionPreview,
  AccountDeletionVerificationType,
} from '@/lib/api/types'

/** 注销影响预览加载状态 */
type AccountDeletionState = 'loading' | 'ready' | 'error'

export type ProfileAccountDeletionSectionProps = Readonly<{
  /** 影响预览加载状态 */
  deletionState: AccountDeletionState
  /** 注销影响预览, 加载中或失败时为空 */
  deletion: AccountDeletionPreview | null
  /** 当前选中的再验证方式 */
  method: AccountDeletionVerificationType
  /** 切换再验证方式 */
  onMethodChange: (method: AccountDeletionVerificationType) => void
  /** 密码再验证输入值 */
  password: string
  /** 更新密码再验证输入值 */
  onPasswordChange: (value: string) => void
  /** 邮箱验证码输入值 */
  code: string
  /** 更新邮箱验证码输入值 */
  onCodeChange: (value: string) => void
  /** 已申请的注销确认挑战标识 */
  challengeId: string
  /** 验证码重发冷却秒数 */
  cooldown: number
  /** 是否正在请求验证码 */
  requestingCode: boolean
  /** 请求发送注销确认验证码 */
  onRequestCode: () => void
  /** 是否正在提交注销请求 */
  deletingAccount: boolean
  /** 打开发起注销前确认弹窗 */
  onRequestDeletion: () => void
  /** 时间格式化(空值回退覆盖文案) */
  formatTime: (value?: string | null) => string
}>

/** 危险区标题与说明 */
function AccountDeletionHeader() {
  const { t } = useI18n()

  return (
    <div className="mb-3">
      <h3
        id="account-deletion-heading"
        className="flex items-center gap-2 text-sm font-medium text-destructive"
      >
        <AlertTriangle className="size-4" aria-hidden />
        {t('settings.profile.accountDeletion.title')}
      </h3>
      <p className="mt-1 text-xs text-muted-foreground">
        {t('settings.profile.accountDeletion.description')}
      </p>
    </div>
  )
}

/** 待注销状态提示与恢复入口 */
function AccountDeletionPendingPanel({
  deletion,
  formatTime,
}: {
  deletion: AccountDeletionPreview
  formatTime: (value?: string | null) => string
}) {
  const { t } = useI18n()

  return (
    <div className="flex flex-col gap-2 rounded-md border border-destructive/30 bg-destructive/5 p-3">
      <p className="text-sm font-medium">
        {t('settings.profile.accountDeletion.pendingTitle')}
      </p>
      <p className="text-xs text-muted-foreground">
        {t('settings.profile.accountDeletion.pendingDescription', {
          date: formatTime(deletion.deletion_due_at),
        })}
      </p>
      <dl className="grid gap-1 text-xs sm:grid-cols-2">
        <div>
          <dt className="text-muted-foreground">
            {t('settings.profile.accountDeletion.pendingRequestedAt')}
          </dt>
          <dd>{formatTime(deletion.deletion_requested_at)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">
            {t('settings.profile.accountDeletion.pendingDueAt')}
          </dt>
          <dd>{formatTime(deletion.deletion_due_at)}</dd>
        </div>
      </dl>
      <Link
        href="/recovery"
        className="w-fit text-sm text-primary underline-offset-4 hover:underline"
      >
        {t('settings.profile.accountDeletion.recover')}
      </Link>
    </div>
  )
}

/** 可办理注销时的资产清单与再验证表单 */
function AccountDeletionForm({
  deletion,
  method,
  onMethodChange,
  password,
  onPasswordChange,
  code,
  onCodeChange,
  challengeId,
  cooldown,
  requestingCode,
  onRequestCode,
  deletingAccount,
  onRequestDeletion,
}: {
  deletion: AccountDeletionPreview
  method: AccountDeletionVerificationType
  onMethodChange: (method: AccountDeletionVerificationType) => void
  password: string
  onPasswordChange: (value: string) => void
  code: string
  onCodeChange: (value: string) => void
  challengeId: string
  cooldown: number
  requestingCode: boolean
  onRequestCode: () => void
  deletingAccount: boolean
  onRequestDeletion: () => void
}) {
  const { t } = useI18n()
  /** 注销可用再验证方式(旧后端缺省按空数组降级) */
  const deletionMethods = deletion.verification_methods ?? []
  /** 资产处置文案按代码本地化, 未知代码回退服务端标签 */
  const assetLabels: Record<string, string> = {
    bot: t('settings.profile.accountDeletion.assetType.bot'),
    mcp: t('settings.profile.accountDeletion.assetType.mcp'),
    a2a: t('settings.profile.accountDeletion.assetType.a2a'),
    skill: t('settings.profile.accountDeletion.assetType.skill'),
    inbound: t('settings.profile.accountDeletion.assetType.inbound'),
  }
  const actionLabels: Record<string, string> = {
    archive_transfer: t('settings.profile.accountDeletion.action.archiveTransfer'),
    disable_transfer: t('settings.profile.accountDeletion.action.disableTransfer'),
    archive: t('settings.profile.accountDeletion.action.archive'),
    revoke: t('settings.profile.accountDeletion.action.revoke'),
  }

  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-muted-foreground">
        {t('settings.profile.accountDeletion.gracePeriod', { days: deletion.grace_days })}
      </p>

      <div>
        <p className="text-xs font-medium">
          {t('settings.profile.accountDeletion.assetsTitle')}
        </p>
        {deletion.assets.disposition.length === 0 ? (
          <p className="mt-1 text-xs text-muted-foreground">
            {t('settings.profile.accountDeletion.noAssets')}
          </p>
        ) : (
          <ul className="mt-1 space-y-1 text-xs">
            {deletion.assets.disposition.map((item) => (
              <li key={item.asset_type} className="flex items-start justify-between gap-2">
                <span className="min-w-0 break-words">
                  {(assetLabels[item.asset_type] ?? item.label)} × {item.total}
                </span>
                <span className="shrink-0 text-muted-foreground">
                  {actionLabels[item.action] ?? item.action_label}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      {deletion.has_third_party_identity && (
        <p className="text-xs text-muted-foreground">
          {t('settings.profile.accountDeletion.thirdPartyNote')}
        </p>
      )}

      {deletionMethods.length === 0 ? (
        <p className="text-xs text-destructive">
          {t('settings.profile.accountDeletion.methodUnavailable')}
        </p>
      ) : (
        <fieldset className="space-y-2">
          <legend className="text-xs font-medium">
            {t('settings.profile.accountDeletion.methodLegend')}
          </legend>
          {deletionMethods.includes('password') && (
            <label className="flex cursor-pointer items-center gap-2 text-sm">
              <input
                type="radio"
                name="account-deletion-verification"
                className="accent-destructive"
                checked={method === 'password'}
                onChange={() => onMethodChange('password')}
              />
              {t('settings.profile.accountDeletion.methodPassword')}
            </label>
          )}
          {deletionMethods.includes('email') && (
            <label className="flex cursor-pointer items-center gap-2 text-sm">
              <input
                type="radio"
                name="account-deletion-verification"
                className="accent-destructive"
                checked={method === 'email'}
                onChange={() => onMethodChange('email')}
              />
              {t('settings.profile.accountDeletion.methodEmail')}
            </label>
          )}

          {method === 'password' ? (
            <div className="space-y-1.5">
              <Label htmlFor="account-deletion-password">
                {t('settings.profile.accountDeletion.passwordLabel')}
              </Label>
              <Input
                id="account-deletion-password"
                type="password"
                value={password}
                onChange={(event) => onPasswordChange(event.target.value)}
                placeholder={t('settings.profile.accountDeletion.passwordPlaceholder')}
                autoComplete="current-password"
                maxLength={128}
                disabled={deletingAccount}
              />
            </div>
          ) : (
            <div className="space-y-1.5">
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="shrink-0 cursor-pointer"
                  onClick={onRequestCode}
                  disabled={requestingCode || cooldown > 0}
                >
                  {cooldown > 0
                    ? t('settings.profile.accountDeletion.resendAfter', {
                        seconds: cooldown,
                      })
                    : t('settings.profile.accountDeletion.sendCode')}
                </Button>
                <Input
                  aria-label={t('settings.profile.accountDeletion.codeLabel')}
                  value={code}
                  onChange={(event) =>
                    onCodeChange(event.target.value.replace(/\D/g, '').slice(0, 8))
                  }
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={8}
                  disabled={deletingAccount || !challengeId}
                />
              </div>
              <p className="text-xs text-muted-foreground">
                {t('settings.profile.accountDeletion.codeHint')}
              </p>
            </div>
          )}
        </fieldset>
      )}

      <Button
        type="button"
        variant="destructive"
        className="w-fit cursor-pointer"
        disabled={deletionMethods.length === 0 || deletingAccount}
        onClick={onRequestDeletion}
      >
        {t('settings.profile.accountDeletion.requestButton')}
      </Button>
    </div>
  )
}

/** 注销危险区主体: 按加载状态与注销进度选择对应视图 */
function AccountDeletionBody({
  deletionState,
  deletion,
  method,
  onMethodChange,
  password,
  onPasswordChange,
  code,
  onCodeChange,
  challengeId,
  cooldown,
  requestingCode,
  onRequestCode,
  deletingAccount,
  onRequestDeletion,
  formatTime,
}: ProfileAccountDeletionSectionProps) {
  const { t } = useI18n()

  if (deletionState === 'loading') {
    return (
      <div className="flex items-center gap-2 py-2 text-sm text-muted-foreground">
        <Loader2 className="size-4 animate-spin" aria-hidden />
        {t('settings.profile.accountDeletion.loading')}
      </div>
    )
  }

  if (deletionState === 'error' || !deletion) {
    return (
      <p className="py-2 text-sm text-muted-foreground">
        {t('settings.profile.accountDeletion.loadFailed')}
      </p>
    )
  }

  if (deletion.is_pending_deletion) {
    return <AccountDeletionPendingPanel deletion={deletion} formatTime={formatTime} />
  }

  return (
    <AccountDeletionForm
      deletion={deletion}
      method={method}
      onMethodChange={onMethodChange}
      password={password}
      onPasswordChange={onPasswordChange}
      code={code}
      onCodeChange={onCodeChange}
      challengeId={challengeId}
      cooldown={cooldown}
      requestingCode={requestingCode}
      onRequestCode={onRequestCode}
      deletingAccount={deletingAccount}
      onRequestDeletion={onRequestDeletion}
    />
  )
}

/**
 * 危险区: 自助注销账号(与上方常规设置明确分隔)
 */
export function ProfileAccountDeletionSection(props: ProfileAccountDeletionSectionProps) {
  return (
    <section
      className="rounded-lg border border-destructive/40 p-4"
      aria-labelledby="account-deletion-heading"
    >
      <AccountDeletionHeader />
      <AccountDeletionBody {...props} />
    </section>
  )
}
