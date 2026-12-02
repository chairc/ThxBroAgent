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
import { useRouter } from 'next/navigation'
import { Link2, Loader2, Unlink, User as UserIcon } from 'lucide-react'
import { toast } from 'sonner'
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { useAuth } from '@/providers/auth-provider'
import { authApi } from '@/lib/api'
import type { AuthConfig, ThirdPartyBinding, UserRole } from '@/lib/api/types'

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
  const { user, isAuthenticated, thirdPartyLogin } = useAuth()
  const [methods, setMethods] = useState<AuthConfig | null>(null)
  const [bindings, setBindings] = useState<ThirdPartyBinding[]>([])
  const [bindingsState, setBindingsState] = useState<'loading' | 'ready' | 'error'>('loading')
  const [unbindTarget, setUnbindTarget] = useState<ThirdPartyBinding | null>(null)
  const [unbinding, setUnbinding] = useState(false)
  const [bindingCode, setBindingCode] = useState<string | null>(null)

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
    </SettingsPanelShell>
  )
}
