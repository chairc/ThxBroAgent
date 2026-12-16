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
 * 设置面板: 个人主页
 *
 * 展示当前登录用户的本地已知字段与第三方账号关联情况;
 * 未登录时给出登录入口, 不显示空字段表。
 * 第三方区块受全局开关控制, 接口失败时只影响本区块, 不阻塞其他设置项。
 */
import { useCallback, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { AlertTriangle, Link2, Loader2, Unlink, User as UserIcon } from 'lucide-react'
import { toast } from 'sonner'
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { useAuth } from '@/providers/auth-provider'
import { authApi } from '@/lib/api'
import type {
  AccountDeletionPreview,
  AccountDeletionVerificationType,
  AuthConfig,
  ThirdPartyBinding,
  UserRole,
} from '@/lib/api/types'

/** 角色 → 文案键 */
const ROLE_LABEL_KEYS: Record<UserRole, MessageKey> = {
  user: 'settings.profile.role.user',
  admin: 'settings.profile.role.admin',
  super_admin: 'settings.profile.role.superAdmin',
}

/** 只读信息行 */
function ProfileRow({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b py-2 text-sm last:border-b-0">
      <span className="shrink-0 text-muted-foreground">{label}</span>
      <span className="min-w-0 break-words text-right">{value}</span>
    </div>
  )
}

export function PanelProfile({ onNavigate }: { onNavigate: () => void }) {
  const { t, locale } = useI18n()
  const router = useRouter()
  const { user, isAuthenticated, thirdPartyLogin, logout } = useAuth()
  const [methods, setMethods] = useState<AuthConfig | null>(null)
  const [bindings, setBindings] = useState<ThirdPartyBinding[]>([])
  const [bindingsState, setBindingsState] = useState<'loading' | 'ready' | 'error'>('loading')
  const [unbindTarget, setUnbindTarget] = useState<ThirdPartyBinding | null>(null)
  const [unbinding, setUnbinding] = useState(false)
  const [bindingCode, setBindingCode] = useState<string | null>(null)
  const [deletion, setDeletion] = useState<AccountDeletionPreview | null>(null)
  const [deletionState, setDeletionState] = useState<'loading' | 'ready' | 'error'>('loading')
  const [deletionMethod, setDeletionMethod] = useState<AccountDeletionVerificationType>('password')
  const [deletionPassword, setDeletionPassword] = useState('')
  const [deletionCode, setDeletionCode] = useState('')
  const [deletionChallengeId, setDeletionChallengeId] = useState('')
  const [deletionCooldown, setDeletionCooldown] = useState(0)
  const [requestingDeletionCode, setRequestingDeletionCode] = useState(false)
  const [deletionDialogOpen, setDeletionDialogOpen] = useState(false)
  const [deletingAccount, setDeletingAccount] = useState(false)

  const loadBindings = useCallback(async () => {
    setBindingsState('loading')
    try {
      const data = await authApi.listThirdPartyBindings()
      setBindings(data.bindings ?? [])
      setBindingsState('ready')
    } catch {
      setBindingsState('error')
    }
  }, [])

  useEffect(() => {
    if (!isAuthenticated) return
    let cancelled = false
    Promise.all([authApi.getLoginMethods(), authApi.listThirdPartyBindings()])
      .then(([config, data]) => {
        if (cancelled) return
        setMethods(config)
        setBindings(data.bindings ?? [])
        setBindingsState('ready')
      })
      .catch(() => {
        if (cancelled) return
        setBindingsState('error')
      })
    return () => {
      cancelled = true
    }
  }, [isAuthenticated])

  // 注销影响预览: 失败只影响危险区, 不阻塞其他设置项
  useEffect(() => {
    if (!isAuthenticated) return
    let cancelled = false
    authApi
      .getAccountDeletionImpact()
      .then((data) => {
        if (cancelled) return
        setDeletion(data)
        setDeletionMethod((data.verification_methods ?? []).includes('password') ? 'password' : 'email')
        setDeletionState('ready')
      })
      .catch(() => {
        if (cancelled) return
        setDeletionState('error')
      })
    return () => {
      cancelled = true
    }
  }, [isAuthenticated])

  // 注销验证码重发冷却
  useEffect(() => {
    if (deletionCooldown <= 0) return
    const timer = window.setTimeout(() => setDeletionCooldown((value) => Math.max(0, value - 1)), 1000)
    return () => window.clearTimeout(timer)
  }, [deletionCooldown])

  if (!isAuthenticated || !user) {
    return (
      <SettingsPanelShell titleKey="settings.profile.title" descriptionKey="settings.profile.description">
        <div className="flex flex-col items-start gap-3 rounded-lg border p-4">
          <p className="text-sm text-muted-foreground">{t('settings.profile.signedOut')}</p>
          <Button
            type="button"
            size="sm"
            onClick={() => {
              onNavigate()
              router.push('/login')
            }}
          >
            {t('settings.profile.signIn')}
          </Button>
        </div>
      </SettingsPanelShell>
    )
  }

  const displayName = user.display_name?.trim() || user.username
  const initial = displayName.slice(0, 1).toUpperCase()
  const empty = t('settings.profile.empty')
  const thirdPartyEnabled = Boolean(methods?.third_party_enabled)
  const availableProviders = (methods?.third_party ?? []).filter(
    (provider) => !bindings.some((binding) => binding.provider_code === provider.code)
  )
  /** 注销可用再验证方式(旧后端缺省按空数组降级) */
  const deletionMethods = deletion?.verification_methods ?? []
  /** 资产处置文案按代码本地化, 未知代码回退服务端标签 */
  const deletionAssetLabels: Record<string, string> = {
    bot: t('settings.profile.accountDeletion.assetType.bot'),
    mcp: t('settings.profile.accountDeletion.assetType.mcp'),
    a2a: t('settings.profile.accountDeletion.assetType.a2a'),
    skill: t('settings.profile.accountDeletion.assetType.skill'),
    inbound: t('settings.profile.accountDeletion.assetType.inbound'),
  }
  const deletionActionLabels: Record<string, string> = {
    archive_transfer: t('settings.profile.accountDeletion.action.archiveTransfer'),
    disable_transfer: t('settings.profile.accountDeletion.action.disableTransfer'),
    archive: t('settings.profile.accountDeletion.action.archive'),
    revoke: t('settings.profile.accountDeletion.action.revoke'),
  }

  const handleBind = async (providerCode: string) => {
    setBindingCode(providerCode)
    try {
      await thirdPartyLogin(providerCode, 'bind')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('settings.profile.thirdParty.actionFailed'))
      setBindingCode(null)
    }
  }

  const handleUnbind = async () => {
    if (!unbindTarget) return
    setUnbinding(true)
    try {
      await authApi.unbindThirdParty(unbindTarget.id)
      setUnbindTarget(null)
      await loadBindings()
      toast.success(t('settings.profile.thirdParty.unbindSuccess'))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('settings.profile.thirdParty.actionFailed'))
    } finally {
      setUnbinding(false)
    }
  }

  const formatTime = (value?: string | null) =>
    value ? new Date(value).toLocaleString(locale) : empty

  /** 发送注销确认验证码(后端仅发往当前账户已验证邮箱) */
  const handleRequestDeletionCode = async () => {
    if (requestingDeletionCode || deletionCooldown > 0) return
    setRequestingDeletionCode(true)
    try {
      const result = await authApi.requestAccountDeletionChallenge()
      setDeletionChallengeId(result.challenge_id)
      setDeletionCooldown(result.resend_after)
      toast.success(t('settings.profile.accountDeletion.codeSent'))
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : t('settings.profile.accountDeletion.failed')
      )
    } finally {
      setRequestingDeletionCode(false)
    }
  }

  /** 确认注销: 再验证通过后账户立即冻结, 30 天后物理清理 */
  const handleDeleteAccount = async () => {
    if (deletionMethod === 'password' && !deletionPassword) {
      toast.error(t('settings.profile.accountDeletion.passwordRequired'))
      return
    }
    if (deletionMethod === 'email' && (!deletionChallengeId || !deletionCode.trim())) {
      toast.error(t('settings.profile.accountDeletion.codeRequired'))
      return
    }
    setDeletingAccount(true)
    try {
      await authApi.requestAccountDeletion({
        verification_type: deletionMethod,
        ...(deletionMethod === 'password'
          ? { password: deletionPassword }
          : { challenge_id: deletionChallengeId, verification_code: deletionCode.trim() }),
      })
      setDeletionDialogOpen(false)
      toast.success(t('settings.profile.accountDeletion.success'))
      // logout 清理本地登录态并跳转登录页
      await logout()
      router.replace('/login')
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : t('settings.profile.accountDeletion.failed')
      )
    } finally {
      setDeletingAccount(false)
    }
  }

  return (
    <SettingsPanelShell titleKey="settings.profile.title" descriptionKey="settings.profile.description">
      <div className="flex flex-col gap-4">
        <div className="flex items-center gap-3">
          <Avatar size="lg">
            {user.avatar ? <AvatarImage src={user.avatar} alt={displayName} /> : null}
            <AvatarFallback>
              {initial || <UserIcon className="size-4" />}
            </AvatarFallback>
          </Avatar>
          <div className="min-w-0">
            <p className="truncate text-sm font-medium">{displayName}</p>
            <p className="truncate text-xs text-muted-foreground">{t(ROLE_LABEL_KEYS[user.role])}</p>
          </div>
        </div>
        <div className="rounded-lg border px-4 py-1">
          <ProfileRow label={t('settings.profile.username')} value={user.username || empty} />
          <ProfileRow label={t('settings.profile.phone')} value={user.phone || empty} />
          <ProfileRow label={t('settings.profile.email')} value={user.email || empty} />
          <ProfileRow label={t('settings.profile.role')} value={t(ROLE_LABEL_KEYS[user.role])} />
          <ProfileRow
            label={t('settings.profile.createdAt')}
            value={user.created_at ? new Date(user.created_at).toLocaleString(locale) : empty}
          />
        </div>

        {thirdPartyEnabled && (
          <section className="rounded-lg border p-4" aria-labelledby="third-party-heading">
            <div className="mb-3">
              <h3 id="third-party-heading" className="text-sm font-medium">
                {t('settings.profile.thirdParty.title')}
              </h3>
              <p className="mt-1 text-xs text-muted-foreground">
                {t('settings.profile.thirdParty.description')}
              </p>
            </div>

            {bindingsState === 'loading' ? (
              <div className="flex items-center gap-2 py-2 text-sm text-muted-foreground">
                <Loader2 className="size-4 animate-spin" aria-hidden />
                {t('settings.profile.thirdParty.loading')}
              </div>
            ) : bindingsState === 'error' ? (
              <p className="py-2 text-sm text-muted-foreground">
                {t('settings.profile.thirdParty.loadFailed')}
              </p>
            ) : (
              <>
                {bindings.length === 0 ? (
                  <p className="py-2 text-sm text-muted-foreground">
                    {t('settings.profile.thirdParty.empty')}
                  </p>
                ) : (
                  <ul className="flex flex-col gap-2">
                    {bindings.map((binding) => (
                      <li
                        key={binding.id}
                        className="flex items-center justify-between gap-3 rounded-md border px-3 py-2"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium">
                            {binding.display_name}
                            {binding.username ? ` · ${binding.username}` : ''}
                          </p>
                          <p className="truncate text-xs text-muted-foreground">
                            {binding.subject_masked}
                            {' · '}
                            {t('settings.profile.thirdParty.boundAt')}: {formatTime(binding.bound_at)}
                          </p>
                        </div>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className="cursor-pointer"
                          onClick={() => setUnbindTarget(binding)}
                        >
                          <Unlink className="size-4" aria-hidden />
                          {t('settings.profile.thirdParty.unbind')}
                        </Button>
                      </li>
                    ))}
                  </ul>
                )}

                {availableProviders.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {availableProviders.map((provider) => (
                      <Button
                        key={provider.code}
                        type="button"
                        size="sm"
                        variant="outline"
                        className="cursor-pointer"
                        disabled={bindingCode !== null}
                        onClick={() => void handleBind(provider.code)}
                      >
                        {bindingCode === provider.code ? (
                          <Loader2 className="size-4 animate-spin" aria-hidden />
                        ) : (
                          <Link2 className="size-4" aria-hidden />
                        )}
                        {t('settings.profile.thirdParty.bind')} {provider.display_name}
                      </Button>
                    ))}
                  </div>
                )}
              </>
            )}
          </section>
        )}

        {/* 危险区: 自助注销账号(与上方常规设置明确分隔) */}
        <section
          className="rounded-lg border border-destructive/40 p-4"
          aria-labelledby="account-deletion-heading"
        >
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

          {deletionState === 'loading' ? (
            <div className="flex items-center gap-2 py-2 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" aria-hidden />
              {t('settings.profile.accountDeletion.loading')}
            </div>
          ) : deletionState === 'error' || !deletion ? (
            <p className="py-2 text-sm text-muted-foreground">
              {t('settings.profile.accountDeletion.loadFailed')}
            </p>
          ) : deletion.is_pending_deletion ? (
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
          ) : (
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
                          {(deletionAssetLabels[item.asset_type] ?? item.label)} × {item.total}
                        </span>
                        <span className="shrink-0 text-muted-foreground">
                          {deletionActionLabels[item.action] ?? item.action_label}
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
                        checked={deletionMethod === 'password'}
                        onChange={() => setDeletionMethod('password')}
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
                        checked={deletionMethod === 'email'}
                        onChange={() => setDeletionMethod('email')}
                      />
                      {t('settings.profile.accountDeletion.methodEmail')}
                    </label>
                  )}

                  {deletionMethod === 'password' ? (
                    <div className="space-y-1.5">
                      <Label htmlFor="account-deletion-password">
                        {t('settings.profile.accountDeletion.passwordLabel')}
                      </Label>
                      <Input
                        id="account-deletion-password"
                        type="password"
                        value={deletionPassword}
                        onChange={(event) => setDeletionPassword(event.target.value)}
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
                          onClick={() => void handleRequestDeletionCode()}
                          disabled={requestingDeletionCode || deletionCooldown > 0}
                        >
                          {deletionCooldown > 0
                            ? t('settings.profile.accountDeletion.resendAfter', {
                                seconds: deletionCooldown,
                              })
                            : t('settings.profile.accountDeletion.sendCode')}
                        </Button>
                        <Input
                          aria-label={t('settings.profile.accountDeletion.codeLabel')}
                          value={deletionCode}
                          onChange={(event) =>
                            setDeletionCode(event.target.value.replace(/\D/g, '').slice(0, 8))
                          }
                          inputMode="numeric"
                          autoComplete="one-time-code"
                          maxLength={8}
                          disabled={deletingAccount || !deletionChallengeId}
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
                onClick={() => setDeletionDialogOpen(true)}
              >
                {t('settings.profile.accountDeletion.requestButton')}
              </Button>
            </div>
          )}
        </section>
      </div>

      <ConfirmDialog
        open={unbindTarget !== null}
        onOpenChange={(open) => {
          if (!open) setUnbindTarget(null)
        }}
        title={t('settings.profile.thirdParty.unbindTitle')}
        description={t('settings.profile.thirdParty.unbindDescription')}
        confirmText={t('settings.profile.thirdParty.unbind')}
        loading={unbinding}
        onConfirm={() => void handleUnbind()}
      />

      <ConfirmDialog
        open={deletionDialogOpen}
        onOpenChange={setDeletionDialogOpen}
        title={t('settings.profile.accountDeletion.confirmTitle')}
        description={t('settings.profile.accountDeletion.confirmDescription', {
          days: deletion?.grace_days ?? 0,
        })}
        confirmText={t('settings.profile.accountDeletion.confirmText')}
        loading={deletingAccount}
        onConfirm={() => void handleDeleteAccount()}
      />
    </SettingsPanelShell>
  )
}
