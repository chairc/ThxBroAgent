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
 * 设置面板: 我的组织
 *
 * 列出当前用户已加入的组织及组织角色，支持切换当前组织；
 * 切换后权限上下文由 AuthProvider 立即刷新。
 */
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import { useI18n } from '@/i18n/provider'
import { useAuth } from '@/providers/auth-provider'
import { cn } from '@/lib/utils'

export function PanelOrganizations() {
  const { t } = useI18n()
  const {
    organizations, activeOrganization, switchOrganization, user,
  } = useAuth()

  const change = async (orgId: string | null) => {
    try {
      await switchOrganization(orgId)
      toast.success(t('settings.organizations.switched'))
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t('settings.organizations.switchFailed'))
    }
  }

  return (
    <SettingsPanelShell
      titleKey="settings.organizations.title"
      descriptionKey="settings.organizations.description"
    >
      {organizations.length === 0 ? (
        <p className="rounded-lg border p-4 text-sm text-muted-foreground">
          {t('settings.organizations.empty')}
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {user?.role !== 'user' && (
            <li>
              <button
                type="button"
                onClick={() => void change(null)}
                className={cn(
                  'flex w-full items-center justify-between gap-3 rounded-lg border px-4 py-3 text-left transition-colors cursor-pointer',
                  !activeOrganization ? 'border-primary bg-primary/5' : 'hover:bg-muted/50',
                )}
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium">{t('settings.organizations.platform')}</p>
                  <p className="text-xs text-muted-foreground">{t('settings.organizations.platformHint')}</p>
                </div>
                {!activeOrganization && <Badge variant="secondary">{t('settings.organizations.current')}</Badge>}
              </button>
            </li>
          )}
          {organizations.map((org) => {
            const selected = activeOrganization?.org_id === org.org_id
            return (
              <li key={org.org_id}>
                <button
                  type="button"
                  onClick={() => void change(org.org_id)}
                  className={cn(
                    'flex w-full items-center justify-between gap-3 rounded-lg border px-4 py-3 text-left transition-colors cursor-pointer',
                    selected ? 'border-primary bg-primary/5' : 'hover:bg-muted/50',
                  )}
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{org.name}</p>
                    <p className="truncate text-xs text-muted-foreground">
                      {org.slug}
                      {org.roles.length > 0 ? ` · ${org.roles.map((role) => role.name).join(', ')}` : ''}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    {org.is_manager && (
                      <Badge variant="outline">{t('settings.organizations.manager')}</Badge>
                    )}
                    {selected && <Badge variant="secondary">{t('settings.organizations.current')}</Badge>}
                    {!selected && org.is_manager && (
                      <span className="text-xs text-primary">
                        {t('settings.organizations.switch')}
                      </span>
                    )}
                  </div>
                </button>
              </li>
            )
          })}
        </ul>
      )}
      {organizations.length === 0 && (
        <p className="mt-2 text-xs text-muted-foreground">
          {t('settings.organizations.hint')}
        </p>
      )}
    </SettingsPanelShell>
  )
}
