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

import type { FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useI18n } from '@/i18n/provider'
import { Eye, EyeOff, Loader2, Lock, Mail, Phone, ShieldCheck } from 'lucide-react'

/** 密码输入框对外属性 */
type PasswordInputProps = {
  /** 输入框 id, 同时关联 Label */
  id: string
  /** 密码明文 */
  value: string
  /** 密码变更回调 */
  onChange: (value: string) => void
  /** 是否明文展示 */
  show: boolean
  /** 切换明文/密文展示 */
  onToggleShow: () => void
  /** 是否禁用输入 */
  disabled: boolean
  /** 最大输入长度 */
  maxLength: number
}

/**
 * 密码输入框
 *
 * 左侧锁图标, 右侧切换明文/密文的可见性按钮, 供手机号与邮箱登录表单共用
 *
 * Args:
 *   props: 输入框 id、密码值、可见性状态与变更回调
 *
 * Returns:
 *  JSX 密码表单项(Label + 输入框 + 可见性切换按钮)
 */
function PasswordInput({
  id,
  value,
  onChange,
  show,
  onToggleShow,
  disabled,
  maxLength,
}: PasswordInputProps) {
  const { t } = useI18n()
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{t('auth.password.passwordLabel')}</Label>
      <div className="relative">
        <Lock className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          id={id}
          type={show ? 'text' : 'password'}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder={t('auth.password.passwordPlaceholder')}
          autoComplete="current-password"
          maxLength={maxLength}
          disabled={disabled}
          className="h-11 pl-10 pr-10"
        />
        <button
          type="button"
          onClick={onToggleShow}
          className="absolute right-2 top-1/2 flex size-7 -translate-y-1/2 cursor-pointer items-center justify-center rounded-md text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
          aria-label={show ? t('auth.password.hide') : t('auth.password.show')}
        >
          {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
        </button>
      </div>
    </div>
  )
}

/** 各密码表单共用的提交与密码状态 */
type PasswordLoginFormSharedProps = {
  /** 是否处于提交中 */
  loading: boolean
  /** 密码明文 */
  password: string
  /** 是否明文展示密码 */
  showPassword: boolean
  /** 密码变更回调 */
  onPasswordChange: (value: string) => void
  /** 切换密码明文/密文展示 */
  onTogglePasswordVisibility: () => void
}

/** 统一身份认证入口对外属性 */
type SsoLoginPanelProps = {
  /** 是否处于跳转/提交中 */
  loading: boolean
  /** 发起 SSO 跳转 */
  onTrigger: () => void
}

/**
 * 统一身份认证入口
 *
 * 展示说明文案、登录按钮与推荐提示
 *
 * Args:
 *   props: 提交中状态与发起回调
 *
 * Returns:
 *  JSX 统一身份认证面板
 */
export function SsoLoginPanel({ loading, onTrigger }: SsoLoginPanelProps) {
  const { t } = useI18n()
  return (
    <div className="space-y-4">
      <p className="text-sm leading-6 text-muted-foreground">
        {t('auth.sso.description')}
      </p>
      <Button className="h-11 w-full cursor-pointer" onClick={onTrigger} disabled={loading}>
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
  )
}

/** 手机号密码登录表单对外属性 */
type PhoneLoginFormProps = PasswordLoginFormSharedProps & {
  /** 手机号 */
  phone: string
  /** 手机号变更回调(仅数字) */
  onPhoneChange: (value: string) => void
  /** 提交登录 */
  onSubmit: (event: FormEvent) => void
}

/**
 * 手机号密码登录表单
 *
 * 展示手机号与密码输入项, 提交由外部校验并请求登录
 *
 * Args:
 *   props: 手机号、密码状态与提交回调
 *
 * Returns:
 *  JSX 手机号密码登录表单
 */
export function PhoneLoginForm({
  phone,
  onPhoneChange,
  password,
  showPassword,
  loading,
  onPasswordChange,
  onTogglePasswordVisibility,
  onSubmit,
}: PhoneLoginFormProps) {
  const { t } = useI18n()
  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <div className="space-y-1.5">
        <Label htmlFor="login-phone">{t('auth.password.phoneLabel')}</Label>
        <div className="relative">
          <Phone className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            id="login-phone"
            value={phone}
            onChange={(event) => onPhoneChange(event.target.value.replace(/\D/g, ''))}
            placeholder={t('auth.password.phonePlaceholder')}
            inputMode="numeric"
            autoComplete="username"
            maxLength={11}
            disabled={loading}
            className="h-11 pl-10"
          />
        </div>
      </div>

      <PasswordInput
        id="login-password"
        value={password}
        onChange={onPasswordChange}
        show={showPassword}
        onToggleShow={onTogglePasswordVisibility}
        disabled={loading}
        maxLength={64}
      />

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
  )
}

/** 邮箱密码登录表单对外属性 */
type EmailLoginFormProps = PasswordLoginFormSharedProps & {
  /** 邮箱地址 */
  email: string
  /** 邮箱变更回调 */
  onEmailChange: (value: string) => void
  /** 提交登录 */
  onSubmit: (event: FormEvent) => void
}

/**
 * 邮箱密码登录表单
 *
 * 展示邮箱与密码输入项, 邮箱或密码为空时禁用提交
 *
 * Args:
 *   props: 邮箱、密码状态与提交回调
 *
 * Returns:
 *  JSX 邮箱密码登录表单
 */
export function EmailLoginForm({
  email,
  onEmailChange,
  password,
  showPassword,
  loading,
  onPasswordChange,
  onTogglePasswordVisibility,
  onSubmit,
}: EmailLoginFormProps) {
  const { t } = useI18n()
  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <div className="space-y-1.5">
        <Label htmlFor="login-email">{t('auth.email.emailLabel')}</Label>
        <div className="relative">
          <Mail className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            id="login-email"
            type="email"
            value={email}
            onChange={(event) => onEmailChange(event.target.value)}
            placeholder={t('auth.email.emailPlaceholder')}
            autoComplete="username"
            maxLength={254}
            disabled={loading}
            className="h-11 pl-10"
          />
        </div>
      </div>
      <PasswordInput
        id="login-email-password"
        value={password}
        onChange={onPasswordChange}
        show={showPassword}
        onToggleShow={onTogglePasswordVisibility}
        disabled={loading}
        maxLength={128}
      />
      <Button
        type="submit"
        className="h-11 w-full cursor-pointer"
        disabled={loading || !email.trim() || !password}
      >
        {loading ? <Loader2 className="size-4 animate-spin" /> : t('auth.password.submit')}
      </Button>
    </form>
  )
}
