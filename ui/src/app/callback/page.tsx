'use client'

import { useEffect, useRef, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { useAuth } from '@/providers/auth-provider'
import { Button } from '@/components/ui/button'
import { useI18n } from '@/i18n/provider'
import { toast } from 'sonner'

/**
 * SSO回调页
 *
 * 统一身份认证(OIDC)登录成功后重定向到此页面, 携带 query 参数 code 与 state。
 * 页面从URL提取参数, 调用后端 /auth/sso/callback 换取JWT令牌,
 * 成功后跳转首页, 失败则提示并引导重新登录。
 */
export default function CallbackPage() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const { handleSSOCallback } = useAuth()
  const { t } = useI18n()
  const processedRef = useRef(false)
  const [error, setError] = useState<string | null>(null)
  const code = searchParams.get('code')

  useEffect(() => {
    // 防止React StrictMode双调用导致重复请求
    if (processedRef.current) return
    processedRef.current = true

    // 缺少授权码属于渲染期即可判定的错误, 不在此处 setState
    if (!code) return

    handleSSOCallback(code, searchParams.get('state') ?? undefined)
      .then(() => {
        toast.success(t('auth.callback.success'))
        router.push('/')
      })
      .catch((err) => {
        const msg = err instanceof Error ? err.message : t('auth.error.ssoCallback')
        setError(msg)
        toast.error(msg)
      })
  }, [code, searchParams, handleSSOCallback, router, t])

  const errorMessage = error ?? (code ? null : t('auth.callback.missingCode'))

  if (errorMessage) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background p-4">
        <div className="w-full max-w-md">
          <div className="bg-card rounded-2xl shadow-xl p-8 border border-border text-center">
            <h1 className="text-xl font-bold text-foreground mb-2">{t('auth.callback.failedTitle')}</h1>
            <p className="text-muted-foreground text-sm mb-6">{errorMessage}</p>
            <Button
              className="w-full"
              onClick={() => router.push('/login')}
            >
              {t('auth.callback.signInAgain')}
            </Button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-background">
      <div className="text-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-foreground mx-auto mb-4"></div>
        <p className="text-muted-foreground">{t('auth.processing')}</p>
      </div>
    </div>
  )
}
