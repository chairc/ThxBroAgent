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

import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import Link from 'next/link'
import { AlertCircle, CheckCircle2, Loader2, Sparkles } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ThemeToggle } from '@/components/toggles/theme-toggle'
import { LocaleToggle } from '@/components/toggles/locale-toggle'
import { useI18n } from '@/i18n/provider'
import { authApi } from '@/lib/api'

/**
 * 账号恢复页(公开)
 *
 * 注销受理后账户被冻结、旧令牌失效, 因此恢复入口不能依赖登录态:
 * 用户在恢复期内用原已验证邮箱收取一次性验证码, 通过后再验证取消注销。
 * 发送验证码接口对任意邮箱返回同一形态, 页面不据此判断账号是否存在。
 */
export default function RecoveryPage() {
  const { t } = useI18n()
  const [email, setEmail] = useState('')
  const [verificationCode, setVerificationCode] = useState('')
  const [challengeId, setChallengeId] = useState('')
  const [resendCountdown, setResendCountdown] = useState(0)
  const [requestingCode, setRequestingCode] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [restored, setRestored] = useState(false)

  useEffect(() => {
    if (resendCountdown <= 0) return
    const timer = window.setTimeout(() => setResendCountdown((value) => Math.max(0, value - 1)), 1000)
    return () => window.clearTimeout(timer)
  }, [resendCountdown])

  const handleRequestCode = async () => {
    if (requestingCode || resendCountdown > 0 || !email.trim()) return
    setRequestingCode(true)
    setError(null)
    try {
      const result = await authApi.requestAccountDeletionRecoveryChallenge(email.trim())
      setChallengeId(result.challenge_id)
      setResendCountdown(result.resend_after)
    } catch (err) {
      setError(err instanceof Error ? err.message : t('auth.recovery.failed'))
    } finally {
      setRequestingCode(false)
    }
  }

  const handleRestore = async (event: FormEvent) => {
    event.preventDefault()
    if (!challengeId || submitting) return
    setSubmitting(true)
    setError(null)
    try {
      await authApi.cancelAccountDeletion({
        identifier: email.trim(),
        verification_type: 'email',
        challenge_id: challengeId,
        verification_code: verificationCode.trim(),
      })
      setRestored(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : t('auth.recovery.failed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-background p-4">
      {/* 背景光晕: 与登录页一致的视觉基线 */}
      <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute -left-24 -top-24 size-72 rounded-full bg-primary/10 blur-3xl" />
        <div className="absolute -bottom-32 -right-20 size-80 rounded-full bg-info-500/10 blur-3xl" />
      </div>

      <div className="absolute right-4 top-4 z-10 flex items-center gap-1">
        <LocaleToggle side="bottom" align="end" />
        <ThemeToggle side="bottom" align="end" />
      </div>

      <div className="relative w-full max-w-[440px]">
        <div className="rounded-3xl border border-border/60 bg-card/80 p-8 shadow-2xl shadow-black/5 backdrop-blur-xl">
          <div className="mb-6 flex flex-col items-center text-center">
            <div className="mb-4 flex size-14 items-center justify-center rounded-2xl bg-gradient-to-br from-primary to-primary/70 text-primary-foreground shadow-lg shadow-primary/20">
              <Sparkles className="size-7" />
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">
              {t('auth.recovery.title')}
            </h1>
            <p className="mt-2 text-sm leading-6 text-muted-foreground">
              {t('auth.recovery.description')}
            </p>
          </div>

          {restored ? (
            <div className="space-y-4">
              <div className="flex items-start gap-2 rounded-lg border border-success-500/20 bg-success-500/5 px-3 py-2.5 text-sm text-success-600 dark:text-success-400">
                <CheckCircle2 className="mt-0.5 size-4 flex-shrink-0" aria-hidden />
                <span className="leading-5">{t('auth.recovery.successDescription')}</span>
              </div>
              <Button asChild className="h-11 w-full cursor-pointer">
                <Link href="/login">{t('auth.recovery.backToSignIn')}</Link>
              </Button>
            </div>
          ) : (
            <form onSubmit={handleRestore} className="space-y-4">
              {error && (
                <div className="flex items-start gap-2 rounded-lg border border-destructive/20 bg-destructive/5 px-3 py-2.5 text-sm text-destructive">
                  <AlertCircle className="mt-0.5 size-4 flex-shrink-0" aria-hidden />
                  <span className="leading-5">{error}</span>
                </div>
              )}

              <div className="space-y-1.5">
                <Label htmlFor="recovery-email">{t('auth.recovery.emailLabel')}</Label>
                <Input
                  id="recovery-email"
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  autoComplete="email"
                  maxLength={254}
                  disabled={submitting}
                  required
                  className="h-11"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="recovery-code">{t('auth.recovery.codeLabel')}</Label>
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
                        ? t('auth.recovery.resendAfter', { seconds: resendCountdown })
                        : t('auth.recovery.sendCode')}
                  </Button>
                  <Input
                    id="recovery-code"
                    value={verificationCode}
                    onChange={(event) =>
                      setVerificationCode(event.target.value.replace(/\D/g, '').slice(0, 8))
                    }
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={8}
                    disabled={submitting}
                    required
                    className="h-9"
                  />
                </div>
                <p className="text-xs text-muted-foreground">{t('auth.recovery.requestedHint')}</p>
              </div>

              <Button
                type="submit"
                className="h-11 w-full cursor-pointer"
                disabled={submitting || !challengeId || verificationCode.length < 6}
              >
                {submitting ? (
                  <>
                    <Loader2 className="size-4 animate-spin" aria-hidden />
                    {t('auth.recovery.submitting')}
                  </>
                ) : (
                  t('auth.recovery.submit')
                )}
              </Button>

              <div className="text-center text-sm">
                <Link
                  href="/login"
                  className="text-primary underline-offset-4 hover:underline"
                >
                  {t('auth.recovery.backToSignIn')}
                </Link>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  )
}
