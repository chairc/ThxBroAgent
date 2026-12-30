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
import { ThemeToggle } from '@/components/toggles/theme-toggle'
import { LocaleToggle } from '@/components/toggles/locale-toggle'
import { useI18n } from '@/i18n/provider'
import { useAppSettings } from '@/providers/app-settings-provider'
import { EmailRegistrationPanel } from './email-registration-panel'
import { LoginBrandHeader } from './login-brand-header'
import { LoginModeTabs } from './login-mode-tabs'
import { EmailLoginForm, PhoneLoginForm, SsoLoginPanel } from './login-forms'
import { ThirdPartyLogin } from './third-party-login'
import { useLoginConfig } from './use-login-config'
import type { LoginMode } from './use-login-config'
import { AlertCircle, CheckCircle2, Loader2 } from 'lucide-react'

const PHONE_REGEX = /^1[3-9]\d{9}$/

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
  const { ssoLogin, handleSSOCallback, passwordLogin, emailLogin, thirdPartyLogin } = useAuth()
  // 品牌名/LOGO 支持后台运行期配置(公开设置接口, 登录前即可读取)
  const {
    app_name: appName,
    app_logo: appLogo,
    app_logo_dark: appLogoDark,
    login_brand_lines: brandLines,
  } = useAppSettings()
  const callbackRef = useRef(false)
  const [loginMode, setLoginMode] = useState<LoginMode>('sso')
  const [loading, setLoading] = useState(false)
  const [processingCode, setProcessingCode] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [justLoggedOut, setJustLoggedOut] = useState(false)
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [email, setEmail] = useState('')
  const [showRegistration, setShowRegistration] = useState(false)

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

  const {
    thirdPartyProviders,
    phoneEnabled,
    emailLoginEnabled,
    availableLoginModes,
    activeLoginMode,
    hasLoginMethod,
    hasAnyRegistration,
  } = useLoginConfig(loginMode)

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
          <LoginBrandHeader
            appName={appName}
            appLogo={appLogo}
            appLogoDark={appLogoDark}
            brandLines={brandLines}
          />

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

              <LoginModeTabs
                modes={availableLoginModes}
                activeMode={activeLoginMode}
                loading={loading}
                onSwitch={switchMode}
              />

              {/* 错误提示 */}
              {error && (
                <div className="mb-4 flex items-start gap-2 rounded-lg border border-destructive/20 bg-destructive/5 px-3 py-2.5 text-sm text-destructive">
                  <AlertCircle className="mt-0.5 size-4 flex-shrink-0" />
                  <span className="leading-5">{error}</span>
                </div>
              )}

              {/* 统一身份认证 */}
              {!showRegistration && activeLoginMode === 'sso' && (
                <SsoLoginPanel loading={loading} onTrigger={triggerSSO} />
              )}

              {/* 手机号密码登录 */}
              {!showRegistration && activeLoginMode === 'phone' && phoneEnabled && (
                <PhoneLoginForm
                  phone={phone}
                  onPhoneChange={setPhone}
                  password={password}
                  showPassword={showPassword}
                  loading={loading}
                  onPasswordChange={setPassword}
                  onTogglePasswordVisibility={() => setShowPassword((prev) => !prev)}
                  onSubmit={handlePasswordSubmit}
                />
              )}

              {/* 邮箱登录 */}
              {!showRegistration && activeLoginMode === 'email' && emailLoginEnabled && (
                <EmailLoginForm
                  email={email}
                  onEmailChange={setEmail}
                  password={password}
                  showPassword={showPassword}
                  loading={loading}
                  onPasswordChange={setPassword}
                  onTogglePasswordVisibility={() => setShowPassword((prev) => !prev)}
                  onSubmit={handleEmailLogin}
                />
              )}

              {hasAnyRegistration && (
                <EmailRegistrationPanel
                  open={showRegistration}
                  email={email}
                  onEmailChange={setEmail}
                  loading={loading}
                  onLoadingChange={setLoading}
                  onError={setError}
                  onOpen={() => { setShowRegistration(true); setError(null) }}
                  onBack={() => { setShowRegistration(false); setError(null) }}
                  onRegistered={() => {
                    sessionStorage.removeItem('just_logged_out')
                    router.push('/')
                  }}
                />
              )}

              {/* 第三方账号登录: 由后台配置启用, 旧后端无 third_party 时整块不渲染 */}
              <ThirdPartyLogin
                providers={thirdPartyProviders}
                loading={loading}
                onTrigger={(providerCode) => void triggerThirdPartyLogin(providerCode)}
              />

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
