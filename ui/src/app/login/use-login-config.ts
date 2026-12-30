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
import { authApi } from '@/lib/api'
import type { AuthConfig } from '@/lib/api'

/** 主登录方式: 统一身份认证 / 手机号密码 / 邮箱 */
export type LoginMode = 'sso' | 'phone' | 'email'

/** 注册渠道配置(登录页仅关心是否支持邮箱注册) */
type RegistrationMethodsState = { enabled: boolean; methods: Array<{ code: string }> }

/** 登录方式默认值: 接口失败或未配置时两种主方式均可用, 避免影响登录 */
const DEFAULT_LOGIN_METHODS: AuthConfig = {
  sso_enabled: true,
  phone_login_enabled: true,
  third_party: [],
}

/** 注册渠道默认关闭 */
const DEFAULT_REGISTRATION_METHODS: RegistrationMethodsState = { enabled: false, methods: [] }

/**
 * 登录页配置加载与登录方式推导
 *
 * 拉取后台配置的登录方式与注册渠道, 并按当前选择推导可用的主登录方式、
 * 生效方式与注册入口门控
 *
 * Args:
 *   loginMode: 用户当前选择的主登录方式
 *
 * Returns:
 *  登录方式展示所需的第三方平台、各方式开关与推导结果
 */
export function useLoginConfig(loginMode: LoginMode) {
  const [loginMethods, setLoginMethods] = useState<AuthConfig>(DEFAULT_LOGIN_METHODS)
  const [registrationMethods, setRegistrationMethods] = useState<RegistrationMethodsState>(
    DEFAULT_REGISTRATION_METHODS,
  )

  useEffect(() => {
    let cancelled = false
    authApi.getRegistrationMethods().then((data) => {
      if (!cancelled) setRegistrationMethods(data)
    }).catch(() => {
      // Older backends omit registration support; keep registration hidden.
    })
    return () => { cancelled = true }
  }, [])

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
  const hasAnyRegistration = registrationMethods.methods.some((method) => method.code === 'email')

  return {
    thirdPartyProviders,
    phoneEnabled,
    emailLoginEnabled,
    availableLoginModes,
    activeLoginMode,
    hasLoginMethod,
    hasAnyRegistration,
  }
}
