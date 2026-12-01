'use client'

/**
 * 设置面板: 个人主页(只读)
 *
 * 仅展示当前登录用户的本地已知字段, 不发起额外请求;
 * 未登录时给出登录入口, 不显示空字段表。
 */
import type { ReactNode } from 'react'
import { useRouter } from 'next/navigation'
import { User as UserIcon } from 'lucide-react'
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { useAuth } from '@/providers/auth-provider'
import type { UserRole } from '@/lib/api/types'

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
  const { user, isAuthenticated } = useAuth()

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
      </div>
    </SettingsPanelShell>
  )
}
