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
import type { SubmitEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useI18n } from '@/i18n/provider'
import { authApi } from '@/lib/api'
import { useAuth } from '@/providers/auth-provider'
import { Loader2 } from 'lucide-react'

/** 注册邮箱来源与写入(与登录表单共用同一份邮箱状态) */
type EmailRegistrationCallbacks = {
  /** 注册邮箱原文 */
  email: string
  /** 外部提交中状态(与登录流程共用) */
  loading: boolean
  /** 写回错误提示 */
  onError: (message: string | null) => void
  /** 更新外部提交中状态 */
  onLoadingChange: (loading: boolean) => void
  /** 注册成功后的跳转处理 */
  onRegistered: () => void
}

/** 邮箱注册流程对外属性 */
type EmailRegistrationPanelProps = EmailRegistrationCallbacks & {
  /** 是否展开注册表单, false 时仅展示进入注册的入口 */
  open: boolean
  /** 邮箱变更回调 */
  onEmailChange: (value: string) => void
  /** 展开注册表单 */
  onOpen: () => void
  /** 返回登录视图 */
  onBack: () => void
}

/**
 * 邮箱注册表单状态与请求流程
 *
 * 维护验证码、注册挑战、倒计时与注册表单字段, 负责发送验证码与提交注册请求
 *
 * Args:
 *   email: 注册邮箱原文
 *   loading: 外部提交中状态, 提交期间禁用重复操作
 *   onError: 写回错误提示的回调
 *   onLoadingChange: 更新外部提交中状态的回调
 *   onRegistered: 注册成功后的跳转处理
 *
 * Returns:
 *   注册表单字段、倒计时/请求状态与提交、发码回调
 */
function useEmailRegistrationFlow({
  email,
  loading,
  onError,
  onLoadingChange,
  onRegistered,
}: EmailRegistrationCallbacks) {
  const { t } = useI18n()
  const { registerEmail } = useAuth()
  const [verificationCode, setVerificationCode] = useState('')
  const [registrationChallengeId, setRegistrationChallengeId] = useState('')
  const [resendCountdown, setResendCountdown] = useState(0)
  const [requestingCode, setRequestingCode] = useState(false)
  const [registerUsername, setRegisterUsername] = useState('')
  const [registerPassword, setRegisterPassword] = useState('')

  useEffect(() => {
    if (resendCountdown <= 0) return
    const timer = window.setTimeout(() => setResendCountdown((value) => Math.max(0, value - 1)), 1000)
    return () => window.clearTimeout(timer)
  }, [resendCountdown])

  /** 注册提交地址: 邮箱原文 */
  const resolveRegistrationTarget = (): string | null => {
    const address = email.trim()
    return address || null
  }

  const handleRequestRegistrationCode = async () => {
    if (requestingCode || resendCountdown > 0) return
    const address = resolveRegistrationTarget()
    if (!address) return
    setRequestingCode(true)
    onError(null)
    try {
      const result = await authApi.requestRegistrationChallenge({
        channel: 'email',
        address,
      })
      setRegistrationChallengeId(result.challenge_id)
      setResendCountdown(result.resend_after)
    } catch (err) {
      onError(err instanceof Error ? err.message : t('auth.error.generic'))
    } finally {
      setRequestingCode(false)
    }
  }

  const handleEmailRegistration = async (e: SubmitEvent) => {
    e.preventDefault()
    if (!registrationChallengeId || loading) return
    onLoadingChange(true)
    onError(null)
    try {
      await registerEmail({
        address: email.trim(),
        challenge_id: registrationChallengeId,
        verification_code: verificationCode,
        username: registerUsername.trim(),
        password: registerPassword,
      })
      onRegistered()
    } catch (err) {
      onError(err instanceof Error ? err.message : t('auth.error.generic'))
    } finally {
      onLoadingChange(false)
    }
  }

  return {
    verificationCode,
    setVerificationCode,
    registrationChallengeId,
    resendCountdown,
    requestingCode,
    registerUsername,
    setRegisterUsername,
    registerPassword,
    setRegisterPassword,
    handleRequestRegistrationCode,
    handleEmailRegistration,
  }
}

/**
 * 邮箱注册入口与表单
 *
 * 关闭时展示进入注册的入口; 展开时渲染邮箱注册表单, 字段状态在组件存活期间保持
 *
 * Args:
 *   props: 注册邮箱、提交状态、开关与回调
 *
 * Returns:
 *  JSX 注册入口或注册表单
 */
export function EmailRegistrationPanel({
  open,
  email,
  onEmailChange,
  loading,
  onLoadingChange,
  onError,
  onOpen,
  onBack,
  onRegistered,
}: EmailRegistrationPanelProps) {
  const { t } = useI18n()
  const {
    verificationCode,
    setVerificationCode,
    registrationChallengeId,
    resendCountdown,
    requestingCode,
    registerUsername,
    setRegisterUsername,
    registerPassword,
    setRegisterPassword,
    handleRequestRegistrationCode,
    handleEmailRegistration,
  } = useEmailRegistrationFlow({ email, loading, onError, onLoadingChange, onRegistered })

  if (!open) {
    return (
      <div className="mt-4 text-center text-sm">
        <button type="button" className="cursor-pointer text-primary underline-offset-4 hover:underline" onClick={onOpen}>
          {t('auth.registration.open')}
        </button>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">{t('auth.registration.title')}</h2>
      <form onSubmit={handleEmailRegistration} className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="register-email">{t('auth.email.emailLabel')}</Label>
          <Input id="register-email" type="email" value={email} onChange={(event) => onEmailChange(event.target.value)} autoComplete="email" maxLength={254} disabled={loading} required />
        </div>
        <div className="flex gap-2">
          <Button type="button" variant="outline" className="shrink-0" onClick={handleRequestRegistrationCode} disabled={requestingCode || loading || !email.trim() || resendCountdown > 0}>
            {requestingCode ? t('common.loading') : resendCountdown > 0 ? t('auth.registration.resendAfter', { seconds: resendCountdown }) : t('auth.registration.sendCode')}
          </Button>
          <Input aria-label={t('auth.registration.code')} value={verificationCode} onChange={(event) => setVerificationCode(event.target.value.replace(/\D/g, '').slice(0, 8))} inputMode="numeric" autoComplete="one-time-code" maxLength={8} disabled={loading || !registrationChallengeId} required />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="register-username">{t('auth.registration.username')}</Label>
          <Input id="register-username" value={registerUsername} onChange={(event) => setRegisterUsername(event.target.value)} autoComplete="username" maxLength={64} disabled={loading} required />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="register-password">{t('auth.registration.password')}</Label>
          <Input id="register-password" type="password" value={registerPassword} onChange={(event) => setRegisterPassword(event.target.value)} autoComplete="new-password" minLength={8} maxLength={128} disabled={loading} required />
        </div>
        <Button type="submit" className="h-11 w-full" disabled={loading || !registrationChallengeId || verificationCode.length < 6 || registerPassword.length < 8 || !registerUsername.trim()}>
          {loading ? <Loader2 className="size-4 animate-spin" /> : t('auth.registration.submit')}
        </Button>
      </form>
      <div className="text-center text-sm">
        <button type="button" className="cursor-pointer text-primary underline-offset-4 hover:underline" onClick={onBack}>
          {t('auth.registration.backToSignIn')}
        </button>
      </div>
    </div>
  )
}
