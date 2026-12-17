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

import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { useAuth, THIRD_PARTY_PENDING_KEY } from '@/providers/auth-provider'
import type { ThirdPartyCallbackOutcome } from '@/providers/auth-provider'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useI18n } from '@/i18n/provider'
import { authApi } from '@/lib/api'
import { toast } from 'sonner'

/** 首次第三方登录待补验证联系方式的结果 */
type RegistrationOutcome = Extract<ThirdPartyCallbackOutcome, { kind: 'registration_required' }>

/** 当前可用的联系方式补验证策略(手机验证码未接入, 仅邮箱可走通) */
function supportsEmailVerification(requirement: RegistrationOutcome['contactRequirement']): boolean {
  return requirement === 'email' || requirement === 'phone_or_email'
}

/**
 * 登录/关联回调页
 *
 * 统一身份认证(OIDC)与第三方平台登录成功后都重定向到此页面, 携带 query 参数 code 与 state。
 * 页面从URL提取参数, 调用后端接口换取JWT令牌(登录)或完成绑定(关联),
 * 成功后跳转首页/设置页, 失败则提示并引导重新登录。
 * 第三方平台与意图在发起授权前写入 sessionStorage, 不放进回调 URL。
 *
 * 第三方首次登录(平台身份尚未绑定本地账号)时不签发令牌, 后端返回待注册凭据;
 * 页面原地渲染联系方式验证与建号表单, 完成后再落盘登录态并跳转首页。
 */
export default function CallbackPage() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const { handleSSOCallback, handleThirdPartyCallback, completeThirdPartyRegistration } = useAuth()
  const { t } = useI18n()
  const processedRef = useRef(false)
  const [error, setError] = useState<string | null>(null)
  const [registration, setRegistration] = useState<RegistrationOutcome | null>(null)
  const [email, setEmail] = useState('')
  const [verificationCode, setVerificationCode] = useState('')
  const [challengeId, setChallengeId] = useState('')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [requestingCode, setRequestingCode] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [resendCountdown, setResendCountdown] = useState(0)
  const code = searchParams.get('code')

  useEffect(() => {
    // 防止React StrictMode双调用导致重复请求
    if (processedRef.current) return
    processedRef.current = true

    // 缺少授权码属于渲染期即可判定的错误, 不在此处 setState
    if (!code) return

    const state = searchParams.get('state') ?? undefined
    const pendingThirdParty =
      typeof window !== 'undefined' && Boolean(sessionStorage.getItem(THIRD_PARTY_PENDING_KEY))

    const run = pendingThirdParty
      ? handleThirdPartyCallback(code, state).then((outcome) => {
          if (outcome.kind === 'bind') {
            toast.success(t('settings.profile.thirdParty.bindSuccess'))
            router.push('/?settings=profile')
            return
          }
          if (outcome.kind === 'registration_required') {
            setRegistration(outcome)
            return
          }
          toast.success(t('auth.callback.success'))
          router.push('/')
        })
      : handleSSOCallback(code, state).then(() => {
          toast.success(t('auth.callback.success'))
          router.push('/')
        })

    run.catch((err) => {
      const msg = err instanceof Error ? err.message : t('auth.error.ssoCallback')
      setError(msg)
      toast.error(msg)
    })
  }, [code, searchParams, handleSSOCallback, handleThirdPartyCallback, router, t])

  // 验证码重发冷却
  useEffect(() => {
    if (resendCountdown <= 0) return
    const timer = window.setTimeout(() => setResendCountdown((value) => Math.max(0, value - 1)), 1000)
    return () => window.clearTimeout(timer)
  }, [resendCountdown])

  const errorMessage = error ?? (code ? null : t('auth.callback.missingCode'))

  /** 发送联系方式验证码(仅对处于待注册状态的凭据有效) */
  const handleRequestCode = async () => {
    if (!registration || requestingCode || resendCountdown > 0 || !email.trim()) return
    setRequestingCode(true)
    setError(null)
    try {
      const result = await authApi.requestThirdPartyRegistrationChallenge({
        pending_token: registration.pendingToken,
        channel: 'email',
        address: email.trim(),
      })
      setChallengeId(result.challenge_id)
      setResendCountdown(result.resend_after)
    } catch (err) {
      setError(err instanceof Error ? err.message : t('auth.error.generic'))
    } finally {
      setRequestingCode(false)
    }
  }

  /** 完成联系方式验证并在同一事务内建号登录 */
  const handleCompleteRegistration = async (event: FormEvent) => {
    event.preventDefault()
    if (!registration || !challengeId || submitting) return
    setSubmitting(true)
    setError(null)
    try {
      await completeThirdPartyRegistration(registration.providerCode, registration.pendingToken, {
        address: email.trim(),
        challenge_id: challengeId,
        verification_code: verificationCode,
        username: username.trim(),
        password,
      })
      toast.success(t('auth.thirdPartyRegistration.success'))
      router.push('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : t('auth.error.generic'))
    } finally {
      setSubmitting(false)
    }
  }

  if (registration) {
    const emailAllowed = supportsEmailVerification(registration.contactRequirement)
    return (
      <div className="min-h-screen flex items-center justify-center bg-background p-4">
        <div className="w-full max-w-md">
          <div className="bg-card rounded-2xl shadow-xl p-8 border border-border">
            <h1 className="text-xl font-bold text-foreground mb-2">
              {t('auth.thirdPartyRegistration.title')}
            </h1>
            <p className="text-muted-foreground text-sm mb-6">
              {t('auth.thirdPartyRegistration.description')}
            </p>

            {error && (
              <p className="mb-4 rounded-lg border border-destructive/20 bg-destructive/5 px-3 py-2.5 text-sm text-destructive">
                {error}
              </p>
            )}

            {!emailAllowed ? (
              <div className="space-y-4">
                <p className="rounded-lg border border-warning-500/40 bg-warning-500/10 px-3 py-2.5 text-sm text-warning-700 dark:text-warning-400">
                  {t('auth.thirdPartyRegistration.phoneUnavailable')}
                </p>
                <Button
                  type="button"
                  variant="outline"
                  className="w-full cursor-pointer"
                  onClick={() => router.push('/login')}
                >
                  {t('auth.thirdPartyRegistration.backToSignIn')}
                </Button>
              </div>
            ) : (
              <form onSubmit={handleCompleteRegistration} className="space-y-4">
                <div className="space-y-1.5">
                  <Label htmlFor="tp-register-email">{t('auth.thirdPartyRegistration.emailLabel')}</Label>
                  <Input
                    id="tp-register-email"
                    type="email"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                    autoComplete="email"
                    maxLength={254}
                    disabled={submitting}
                    required
                  />
                </div>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    className="shrink-0 cursor-pointer"
                    onClick={() => void handleRequestCode()}
                    disabled={requestingCode || submitting || !email.trim() || resendCountdown > 0}
                  >
                    {requestingCode
                      ? t('common.loading')
                      : resendCountdown > 0
                        ? t('auth.thirdPartyRegistration.resendAfter', { seconds: resendCountdown })
                        : t('auth.thirdPartyRegistration.sendCode')}
                  </Button>
                  <Input
                    aria-label={t('auth.thirdPartyRegistration.codeLabel')}
                    value={verificationCode}
                    onChange={(event) => setVerificationCode(event.target.value.replace(/\D/g, '').slice(0, 8))}
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={8}
                    disabled={submitting || !challengeId}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tp-register-username">{t('auth.thirdPartyRegistration.username')}</Label>
                  <Input
                    id="tp-register-username"
                    value={username}
                    onChange={(event) => setUsername(event.target.value)}
                    autoComplete="username"
                    maxLength={64}
                    disabled={submitting}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tp-register-password">{t('auth.thirdPartyRegistration.password')}</Label>
                  <Input
                    id="tp-register-password"
                    type="password"
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    autoComplete="new-password"
                    minLength={8}
                    maxLength={128}
                    disabled={submitting}
                    required
                  />
                </div>
                <Button
                  type="submit"
                  className="w-full cursor-pointer"
                  disabled={
                    submitting ||
                    !challengeId ||
                    verificationCode.length < 6 ||
                    !username.trim() ||
                    password.length < 8
                  }
                >
                  {submitting
                    ? t('auth.thirdPartyRegistration.submitting')
                    : t('auth.thirdPartyRegistration.submit')}
                </Button>
                <div className="text-center text-sm">
                  <button
                    type="button"
                    className="cursor-pointer text-primary underline-offset-4 hover:underline"
                    onClick={() => router.push('/login')}
                  >
                    {t('auth.thirdPartyRegistration.backToSignIn')}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      </div>
    )
  }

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
