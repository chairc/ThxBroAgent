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

import { useI18n } from '@/i18n/provider'
import { cn } from '@/lib/utils'
import { Mail, Phone, ShieldCheck } from 'lucide-react'
import type { LoginMode } from './use-login-config'

/** 登录方式切换对外属性 */
type LoginModeTabsProps = {
  /** 可用的主登录方式(按展示顺序) */
  modes: LoginMode[]
  /** 当前生效的主登录方式 */
  activeMode: LoginMode | null
  /** 是否处于提交中(禁用切换) */
  loading: boolean
  /** 切换主登录方式 */
  onSwitch: (mode: LoginMode) => void
}

/**
 * 登录方式切换标签
 *
 * 统一身份认证 / 手机号 / 邮箱, 仅多种可用时展示
 *
 * Args:
 *   props: 可用方式列表、当前方式、提交中状态与切换回调
 *
 * Returns:
 *  JSX 标签栏, 仅一种可用方式时返回 null
 */
export function LoginModeTabs({ modes, activeMode, loading, onSwitch }: LoginModeTabsProps) {
  const { t } = useI18n()
  if (modes.length <= 1) return null

  return (
    <div
      className={cn(
        'mb-6 grid gap-1 rounded-xl bg-muted p-1',
        modes.length === 3 ? 'grid-cols-3' : 'grid-cols-2',
      )}
      role="tablist"
      aria-label={t('auth.tab.aria')}
    >
      {modes.map((item) => {
        const Icon = item === 'sso' ? ShieldCheck : item === 'phone' ? Phone : Mail
        const label =
          item === 'sso'
            ? t('auth.tab.sso')
            : item === 'phone'
              ? t('auth.tab.password')
              : t('auth.tab.email')
        return (
          <button
            key={item}
            type="button"
            role="tab"
            aria-selected={activeMode === item}
            disabled={loading}
            onClick={() => onSwitch(item)}
            className={cn(
              'flex cursor-pointer items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-all',
              activeMode === item
                ? 'bg-background text-foreground shadow-sm'
                : 'text-muted-foreground hover:text-foreground',
              loading && 'cursor-not-allowed opacity-60',
            )}
          >
            <Icon className="size-4" />
            {label}
          </button>
        )
      })}
    </div>
  )
}
