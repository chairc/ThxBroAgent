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

import { Button } from '@/components/ui/button'
import { useI18n } from '@/i18n/provider'
import type { ThirdPartyProvider } from '@/lib/api'
import { Sparkles } from 'lucide-react'

/** 第三方登录入口对外属性 */
type ThirdPartyLoginProps = {
  /** 后台启用的第三方平台(旧后端无该字段时为空数组) */
  providers: ThirdPartyProvider[]
  /** 是否处于提交中 */
  loading: boolean
  /** 跳转指定平台的授权页(登录意图) */
  onTrigger: (providerCode: string) => void
}

/**
 * 第三方账号登录入口
 *
 * 由后台配置启用, 旧后端无 third_party 配置时整块不渲染
 *
 * Args:
 *   props: 第三方平台列表、提交中状态与触发回调
 *
 * Returns:
 *  JSX 分隔线与各平台登录按钮, 无可用平台时返回 null
 */
export function ThirdPartyLogin({ providers, loading, onTrigger }: ThirdPartyLoginProps) {
  const { t } = useI18n()
  if (providers.length === 0) return null

  return (
    <div className="mt-6 space-y-2">
      <div className="flex items-center gap-3">
        <span className="h-px flex-1 bg-border" />
        <span className="text-xs text-muted-foreground">{t('auth.thirdParty.divider')}</span>
        <span className="h-px flex-1 bg-border" />
      </div>
      {providers.map((provider) => (
        <Button
          key={provider.code}
          type="button"
          variant="outline"
          className="h-11 w-full cursor-pointer"
          disabled={loading}
          onClick={() => void onTrigger(provider.code)}
        >
          {provider.icon_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={provider.icon_url}
              alt=""
              aria-hidden
              className="size-4 rounded"
            />
          ) : (
            <Sparkles className="size-4" />
          )}
          {t('auth.thirdParty.continueWith', { provider: provider.display_name })}
        </Button>
      ))}
    </div>
  )
}
