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
import { useAuth } from '@/providers/auth-provider'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ThemeToggle } from '@/components/toggles/theme-toggle'
import { LocaleToggle } from '@/components/toggles/locale-toggle'
import { useI18n } from '@/i18n/provider'
import { authApi } from '@/lib/api'
import type { AuthConfig, LoginBrandLineStyle } from '@/lib/api'
import { useAppSettings } from '@/providers/app-settings-provider'
import { cn } from '@/lib/utils'
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Mail,
  Phone,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'

/** 主登录方式: 统一身份认证 / 手机号密码 / 邮箱 */
type LoginMode = 'sso' | 'phone' | 'email'

const PHONE_REGEX = /^1[3-9]\d{9}$/

/** 登录页标语行样式 → 具体排版 class(由后台通用配置选择预设) */
const BRAND_LINE_STYLE_CLASS: Record<LoginBrandLineStyle, string> = {
  default: 'mt-2 text-sm text-muted-foreground',
  subtle: 'mt-0.5 text-xs text-muted-foreground',
  accent: 'mt-0.5 text-xs text-primary',
}

/**
 * 登录页
 *
 * 三重职责(按优先级):
 * 1. SSO回调处理: 若URL含code参数(IdP重定向回/login?code=xxx&state=xxx),
 *    调用后端换取JWT令牌,成功后跳转首页。优先级最高,确保登出后重新登录正常。
 * 2. 登出保护: 若sessionStorage中存在just_logged_out标记(由logout设置),
 *    展示登出提示,避免IdP SSO会话未清除时"登出即登录"。
 * 3. 登录方式选择: 默认统一身份认证(SSO),也可切换为手机号+密码登录。
 *    不再自动跳转IdP,否则用户没有机会选择其他登录方式。
 */
export default function LoginPage() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const { t } = useI18n()
  const { ssoLogin, handleSSOCallback, passwordLogin, emailLogin, registerEmail, thirdPartyLogin } = useAuth()
  // 品牌名/LOGO 支持后台运行期配置(公开设置接口, 登录前即可读取)
  const {
    app_name: appName,
    app_logo: appLogo,
    app_logo_dark: appLogoDark,
    login_brand_lines: brandLines,
  } = useAppSettings()
  const callbackRef = useRef(false)
  const [loginMode, setLoginMode] = useState<LoginMode>('sso')
  /** 超级管理员配置的可用登录方式(加载失败时保持两种均可用,避免影响登录) */
  const [loginMethods, setLoginMethods] = useState<AuthConfig>({
    sso_enabled: true,
    phone_login_enabled: true,
    third_party: [],
  })
  const [loading, setLoading] = useState(false)
  const [processingCode, setProcessingCode] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [justLoggedOut, setJustLoggedOut] = useState(false)
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [email, setEmail] = useState('')
  const [registrationMethods, setRegistrationMethods] = useState<{ enabled: boolean; methods: Array<{ code: string }> }>({ enabled: false, methods: [] })
  const [showRegistration, setShowRegistration] = useState(false)
  const [registerUsername, setRegisterUsername] = useState('')
  const [registerPassword, setRegisterPassword] = useState('')
  const [verificationCode, setVerificationCode] = useState('')
  const [registrationChallengeId, setRegistrationChallengeId] = useState('')
  const [resendCountdown, setResendCountdown] = useState(0)
  const [requestingCode, setRequestingCode] = useState(false)

  useEffect(() => {
    // SSO回调处理优先: IdP重定向到/login?code=xxx&state=xxx时,用授权码换取JWT令牌
    // 必须在登出标记之前处理,否则登出后IdP重定向回带code的URL会被当作登出页显示
    const code = searchParams.get('code')
    if (code) {
      if (callbackRef.current) return
      callbackRef.current = true
      // 有code说明用户已通过IdP认证,清除登出标记
      sessionStorage.removeItem('just_logged_out')
      setLoading(true)
      setProcessingCode(true)
      handleSSOCallback(code, searchParams.get('state') ?? undefined)
        .then(() => {
          router.push('/')
        })
        .catch((err) => {
          const msg = err instanceof Error ? err.message : t('auth.error.ssoCallback')
          setError(msg)
          setProcessingCode(false)
          setLoading(false)
        })
      return
    }

    // 登出标记处理: 展示登出提示,不自动跳转IdP,由用户选择登录方式
    if (sessionStorage.getItem('just_logged_out') === 'true') {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 初始化读取会话存储是合法的一次性同步
      setJustLoggedOut(true)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    let cancelled = false
    authApi.getRegistrationMethods().then((data) => {
      if (!cancelled) setRegistrationMethods(data)
    }).catch(() => {
      // Older backends omit registration support; keep registration hidden.
    })
    return () => { cancelled = true }
  }, [])

  useEffect(() => {
    if (resendCountdown <= 0) return
    const timer = window.setTimeout(() => setResendCountdown((value) => Math.max(0, value - 1)), 1000)
    return () => window.clearTimeout(timer)
  }, [resendCountdown])

  // 获取管理员配置的可用登录方式: 仅剩一种时直接进入该方式,并隐藏切换入口
  useEffect(() => {
    let cancelled = false
    authApi
      .getLoginMethods()
      .then((data) => {
        if (cancelled || !data) return
        setLoginMethods(data)
      })
      .catch(() => {
        // 获取失败时保持默认可用方式,不影响正常登录
      })
    return () => {
      cancelled = true
    }
  }, [])

  /** 已启用的第三方平台(旧后端无该字段时按空数组降级) */
  const thirdPartyProviders = loginMethods.third_party ?? []
  const ssoEnabled = loginMethods.sso_enabled
  const phoneEnabled = Boolean(loginMethods.phone_login_enabled)
  const emailLoginEnabled = Boolean(loginMethods.email_login_enabled)
  /** 可展示的主登录方式(按统一身份认证、手机号、邮箱顺序) */
  const availableLoginModes: LoginMode[] = [
    ...(ssoEnabled ? (['sso'] as const) : []),
    ...(phoneEnabled ? (['phone'] as const) : []),
    ...(emailLoginEnabled ? (['email'] as const) : []),
  ]
  /** 生效的主方式: 后端关闭当前方式时回落到第一个可用方式 */
  const activeLoginMode: LoginMode | null = availableLoginModes.includes(loginMode)
    ? loginMode
    : availableLoginModes[0] ?? null
  /** 是否存在可用登录方式(防御性: 后端已校验至少启用一种) */
  const hasLoginMethod = availableLoginModes.length > 0 || thirdPartyProviders.length > 0
  /** 注册渠道门控: 当前仅支持邮箱注册 */
  const hasEmailRegistration = registrationMethods.methods.some((method) => method.code === 'email')
  const hasAnyRegistration = hasEmailRegistration

  const switchMode = (nextMode: LoginMode) => {
    if (loading || nextMode === activeLoginMode) return
    setLoginMode(nextMode)
    setError(null)
  }

  const triggerSSO = async () => {
    setLoading(true)
    setError(null)
    setJustLoggedOut(false)
    // 用户手动点击登录,移除登出标记
    sessionStorage.removeItem('just_logged_out')
    try {
      await ssoLogin()
    } catch (err) {
      // 展示真实失败原因(接口404/CORS/网络不通/SSO未配置等),便于快速定位
      setError(err instanceof Error ? t('auth.error.ssoFailedDetail', { detail: err.message }) : t('auth.error.ssoFailed'))
    } finally {
      setLoading(false)
    }
  }

  const handlePasswordSubmit = async (e: FormEvent) => {    e.preventDefault()
    if (loading) return

    const trimmedPhone = phone.trim()
    if (!PHONE_REGEX.test(trimmedPhone)) {
      setError(t('auth.error.invalidPhone'))
      return
    }
    if (!password) {
      setError(t('auth.error.passwordRequired'))
      return
    }

    setLoading(true)
    setError(null)
    setJustLoggedOut(false)
    try {
      await passwordLogin(trimmedPhone, password)
      sessionStorage.removeItem('just_logged_out')
      router.push('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : t('auth.error.generic'))
    } finally {
      setLoading(false)
    }
  }

  const handleEmailLogin = async (e: FormEvent) => {
    e.preventDefault()
    if (loading) return
    setLoading(true)
    setError(null)
    try {
      await emailLogin(email.trim(), password)
      sessionStorage.removeItem('just_logged_out')
      router.push('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : t('auth.error.generic'))
    } finally {
      setLoading(false)
    }
  }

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
    setError(null)
    try {
      const result = await authApi.requestRegistrationChallenge({
        channel: 'email',
        address,
      })
      setRegistrationChallengeId(result.challenge_id)
      setResendCountdown(result.resend_after)
    } catch (err) {
      setError(err instanceof Error ? err.message : t('auth.error.generic'))
    } finally {
      setRequestingCode(false)
    }
  }

  const handleEmailRegistration = async (e: FormEvent) => {
    e.preventDefault()
    if (!registrationChallengeId || loading) return
    setLoading(true)
    setError(null)
    try {
      await registerEmail({
        address: email.trim(),
        challenge_id: registrationChallengeId,
        verification_code: verificationCode,
        username: registerUsername.trim(),
        password: registerPassword,
      })
      sessionStorage.removeItem('just_logged_out')
      router.push('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : t('auth.error.generic'))
    } finally {
      setLoading(false)
    }
  }

  /** 跳转第三方平台授权页(登录意图) */
  const triggerThirdPartyLogin = async (providerCode: string) => {
    if (loading) return
    setLoading(true)
    setError(null)
    setJustLoggedOut(false)
    sessionStorage.removeItem('just_logged_out')
    try {
      await thirdPartyLogin(providerCode, 'login')
    } catch (err) {
      setError(
        err instanceof Error
          ? t('auth.error.thirdPartyFailedDetail', { detail: err.message })
          : t('auth.error.thirdPartyFailed')
      )
      setLoading(false)
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-background p-4">
      {/* 背景光晕: 低透明度主题色, 明暗模式自适应 */}
      <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute -left-24 -top-24 size-72 rounded-full bg-primary/10 blur-3xl" />
        <div className="absolute -bottom-32 -right-20 size-80 rounded-full bg-info-500/10 blur-3xl" />
      </div>

      {/* 右上角主题与语言切换: 与系统内同类入口共用同一套逻辑 */}
      <div className="absolute right-4 top-4 z-10 flex items-center gap-1">
        <LocaleToggle side="bottom" align="end" />
        <ThemeToggle side="bottom" align="end" />
      </div>

      <div className="relative w-full max-w-[440px]">
        <div className="rounded-3xl border border-border/60 bg-card/80 p-8 shadow-2xl shadow-black/5 backdrop-blur-xl">
          {/* 品牌区 */}
          <div className="mb-8 flex flex-col items-center text-center">
            {/* 深色 LOGO 通过 dark: 变体自动切换, 未配置时沿用浅色版本 */}
            {appLogoDark ? (
              <>
                {appLogo ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={appLogo}
                    alt={appName}
                    className="mb-4 size-14 rounded-2xl object-cover shadow-lg shadow-primary/20 dark:hidden"
                  />
                ) : (
                  <div className="mb-4 flex size-14 items-center justify-center rounded-2xl bg-gradient-to-br from-primary to-primary/70 text-primary-foreground shadow-lg shadow-primary/20 dark:hidden">
                    <Sparkles className="size-7" />
                  </div>
                )}
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={appLogoDark}
                  alt={appName}
                  className="mb-4 hidden size-14 rounded-2xl object-cover shadow-lg shadow-primary/20 dark:block"
                />
              </>
            ) : appLogo ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={appLogo}
                alt={appName}
                className="mb-4 size-14 rounded-2xl object-cover shadow-lg shadow-primary/20"
              />
            ) : (
              <div className="mb-4 flex size-14 items-center justify-center rounded-2xl bg-gradient-to-br from-primary to-primary/70 text-primary-foreground shadow-lg shadow-primary/20">
                <Sparkles className="size-7" />
              </div>
            )}
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">{appName}</h1>
            {/* 标语行: 内容与样式均来自后台「通用配置」, 未配置时使用默认文案 */}
            {brandLines.map((line, index) => (
              <p key={`${index}-${line.text}`} className={BRAND_LINE_STYLE_CLASS[line.style]}>
                {line.text}
              </p>
            ))}
          </div>

          {processingCode ? (
            <div className="flex flex-col items-center py-8">
              <Loader2 className="size-8 animate-spin text-primary" />
              <p className="mt-3 text-sm text-muted-foreground">{t('auth.processing')}</p>
            </div>
          ) : (
            <>
              {/* 登出提示 */}
              {justLoggedOut && (
                <div className="mb-4 flex items-start gap-2 rounded-lg border border-success-500/20 bg-success-500/5 px-3 py-2.5 text-sm text-success-600 dark:text-success-400">
                  <CheckCircle2 className="mt-0.5 size-4 flex-shrink-0" />
                  <span className="leading-5">{t('auth.loggedOut')}</span>
                </div>
              )}

              {/* 登录方式切换: 统一身份认证 / 手机号 / 邮箱, 仅多种可用时展示 */}
              {availableLoginModes.length > 1 && (
                <div
                  className={cn(
                    'mb-6 grid gap-1 rounded-xl bg-muted p-1',
                    availableLoginModes.length === 3 ? 'grid-cols-3' : 'grid-cols-2',
                  )}
                  role="tablist"
                  aria-label={t('auth.tab.aria')}
                >
                  {availableLoginModes.map((item) => {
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
                        aria-selected={activeLoginMode === item}
                        disabled={loading}
                        onClick={() => switchMode(item)}
                        className={cn(
                          'flex cursor-pointer items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-all',
                          activeLoginMode === item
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
              )}

              {/* 错误提示 */}
              {error && (
                <div className="mb-4 flex items-start gap-2 rounded-lg border border-destructive/20 bg-destructive/5 px-3 py-2.5 text-sm text-destructive">
                  <AlertCircle className="mt-0.5 size-4 flex-shrink-0" />
                  <span className="leading-5">{error}</span>
                </div>
              )}

              {/* 统一身份认证 */}
              {!showRegistration && activeLoginMode === 'sso' && (
                <div className="space-y-4">
                  <p className="text-sm leading-6 text-muted-foreground">
                    {t('auth.sso.description')}
                  </p>
                  <Button className="h-11 w-full cursor-pointer" onClick={triggerSSO} disabled={loading}>
                    {loading ? (
                      <>
                        <Loader2 className="size-4 animate-spin" />
                        {t('auth.sso.redirecting')}
                      </>
                    ) : (
                      <>
                        <ShieldCheck className="size-4" />
                        {t('auth.sso.submit')}
                      </>
                    )}
                  </Button>
                  <p className="text-center text-xs text-muted-foreground">
                    {t('auth.sso.recommended')}
                  </p>
                </div>
              )}

              {/* 手机号密码登录 */}
              {!showRegistration && activeLoginMode === 'phone' && phoneEnabled && (
                <form onSubmit={handlePasswordSubmit} className="space-y-4">
                  <div className="space-y-1.5">
                    <Label htmlFor="login-phone">{t('auth.password.phoneLabel')}</Label>
                    <div className="relative">
                      <Phone className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                      <Input
                        id="login-phone"
                        value={phone}
                        onChange={(e) => setPhone(e.target.value.replace(/\D/g, ''))}
                        placeholder={t('auth.password.phonePlaceholder')}
                        inputMode="numeric"
                        autoComplete="username"
                        maxLength={11}
                        disabled={loading}
                        className="h-11 pl-10"
                      />
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <Label htmlFor="login-password">{t('auth.password.passwordLabel')}</Label>
                    <div className="relative">
                      <Lock className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                      <Input
                        id="login-password"
                        type={showPassword ? 'text' : 'password'}
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        placeholder={t('auth.password.passwordPlaceholder')}
                        autoComplete="current-password"
                        maxLength={64}
                        disabled={loading}
                        className="h-11 pl-10 pr-10"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((prev) => !prev)}
                        className="absolute right-2 top-1/2 flex size-7 -translate-y-1/2 cursor-pointer items-center justify-center rounded-md text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
                        aria-label={showPassword ? t('auth.password.hide') : t('auth.password.show')}
                      >
                        {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                      </button>
                    </div>
                  </div>

                  <Button type="submit" className="h-11 w-full cursor-pointer" disabled={loading}>
                    {loading ? (
                      <>
                        <Loader2 className="size-4 animate-spin" />
                        {t('auth.password.submitting')}
                      </>
                    ) : (
                      t('auth.password.submit')
                    )}
                  </Button>
                  <p className="text-center text-xs text-muted-foreground">
                    {t('auth.password.hint')}
                  </p>
                </form>
              )}

              {/* 邮箱登录 */}
              {!showRegistration && activeLoginMode === 'email' && emailLoginEnabled && (
                <form onSubmit={handleEmailLogin} className="space-y-4">
                  <div className="space-y-1.5">
                    <Label htmlFor="login-email">{t('auth.email.emailLabel')}</Label>
                    <div className="relative">
                      <Mail className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                      <Input
                        id="login-email"
                        type="email"
                        value={email}
                        onChange={(event) => setEmail(event.target.value)}
                        placeholder={t('auth.email.emailPlaceholder')}
                        autoComplete="username"
                        maxLength={254}
                        disabled={loading}
                        className="h-11 pl-10"
                      />
                    </div>
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="login-email-password">{t('auth.password.passwordLabel')}</Label>
                    <div className="relative">
                      <Lock className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                      <Input
                        id="login-email-password"
                        type={showPassword ? 'text' : 'password'}
                        value={password}
                        onChange={(event) => setPassword(event.target.value)}
                        placeholder={t('auth.password.passwordPlaceholder')}
                        autoComplete="current-password"
                        maxLength={128}
                        disabled={loading}
                        className="h-11 pl-10 pr-10"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((prev) => !prev)}
                        className="absolute right-2 top-1/2 flex size-7 -translate-y-1/2 cursor-pointer items-center justify-center rounded-md text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
                        aria-label={showPassword ? t('auth.password.hide') : t('auth.password.show')}
                      >
                        {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                      </button>
                    </div>
                  </div>
                  <Button type="submit" className="h-11 w-full cursor-pointer" disabled={loading || !email.trim() || !password}>
                    {loading ? <Loader2 className="size-4 animate-spin" /> : t('auth.password.submit')}
                  </Button>
                </form>
              )}

              {!showRegistration && hasAnyRegistration && (
                <div className="mt-4 text-center text-sm">
                  <button type="button" className="cursor-pointer text-primary underline-offset-4 hover:underline" onClick={() => { setShowRegistration(true); setError(null) }}>
                    {t('auth.registration.open')}
                  </button>
                </div>
              )}

              {showRegistration && hasAnyRegistration && (
                <div className="space-y-4">
                  <h2 className="text-lg font-semibold">{t('auth.registration.title')}</h2>
                  <form onSubmit={handleEmailRegistration} className="space-y-4">
                    <div className="space-y-1.5">
                      <Label htmlFor="register-email">{t('auth.email.emailLabel')}</Label>
                      <Input id="register-email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" maxLength={254} disabled={loading} required />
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
                    <button type="button" className="cursor-pointer text-primary underline-offset-4 hover:underline" onClick={() => { setShowRegistration(false); setError(null) }}>
                      {t('auth.registration.backToSignIn')}
                    </button>
                  </div>
                </div>
              )}

              {/* 第三方账号登录: 由后台配置启用, 旧后端无 third_party 时整块不渲染 */}
              {thirdPartyProviders.length > 0 && (
                <div className="mt-6 space-y-2">
                  <div className="flex items-center gap-3">
                    <span className="h-px flex-1 bg-border" />
                    <span className="text-xs text-muted-foreground">{t('auth.thirdParty.divider')}</span>
                    <span className="h-px flex-1 bg-border" />
                  </div>
                  {thirdPartyProviders.map((provider) => (
                    <Button
                      key={provider.code}
                      type="button"
                      variant="outline"
                      className="h-11 w-full cursor-pointer"
                      disabled={loading}
                      onClick={() => void triggerThirdPartyLogin(provider.code)}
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
              )}

              {/* 防御性兜底: 后端已校验至少启用一种登录方式,异常配置时提示联系管理员 */}
              {!hasLoginMethod && (
                <div className="flex items-start gap-2 rounded-lg border border-destructive/20 bg-destructive/5 px-3 py-2.5 text-sm text-destructive">
                  <AlertCircle className="mt-0.5 size-4 flex-shrink-0" />
                  <span className="leading-5">{t('auth.noMethod')}</span>
                </div>
              )}
            </>
          )}
        </div>

        <p className="mt-6 text-center text-xs text-muted-foreground">
          {t('auth.terms')}
        </p>
      </div>
    </div>
  )
}
