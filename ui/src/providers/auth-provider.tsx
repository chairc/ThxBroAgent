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

import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { authApi, setToken, removeToken, getToken, setRefreshToken, getRefreshToken, onAuthExpired, API_CONFIG } from '@/lib/api'
import { useI18n } from '@/i18n/provider'
import { resolveClientLocale } from '@/i18n/client'
import { translate } from '@/i18n/translate'
import type { User, SSOLoginResponse, ThirdPartyLoginResponse, OrganizationAccess } from '@/lib/api'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

const USER_KEY = 'auth_user'
/** 发起第三方授权前暂存的平台与意图(回调页据此区分登录/绑定) */
export const THIRD_PARTY_PENDING_KEY = 'third_party_pending'

/** 第三方回调结果 */
export type ThirdPartyCallbackOutcome =
  | { kind: 'login' }
  | { kind: 'bind'; providerCode: string }
  | {
      kind: 'registration_required'
      providerCode: string
      pendingToken: string
      contactRequirement: 'none' | 'phone' | 'email' | 'phone_or_email'
      expiresIn: number
    }

/** 第三方首登补验证联系方式并建号的表单参数(不含一次性待注册凭据) */
export type ThirdPartyRegistrationFormParams = {
  address: string
  challenge_id: string
  verification_code: string
  username: string
  password: string
}

/** 第三方授权意图 */
export type ThirdPartyIntent = 'login' | 'bind'

interface AuthContextType {
  user: User | null
  isLoading: boolean
  isAuthenticated: boolean
  /** 是否为管理员或超管(admin/super_admin) */
  isAdmin: boolean
  /** 是否为超级管理员(super_admin) */
  isSuperAdmin: boolean
  /** 平台作用域有效权限码 */
  permissions: string[]
  /** 已加入组织摘要 */
  organizations: OrganizationAccess[]
  /** 当前选中的组织 */
  activeOrganization: OrganizationAccess | null
  /** 可管理的组织(owner/admin) */
  managedOrganizations: OrganizationAccess[]
  /** 是否至少管理一个组织 */
  isOrgManager: boolean
  /** 是否拥有权限码；传 orgId 时检查该组织作用域 */
  can: (code: string, orgId?: string) => boolean
  /** 切换当前组织(null=平台作用域) */
  switchOrganization: (orgId: string | null) => Promise<void>
  /** 跳转到统一身份认证授权页发起 SSO 登录 */
  ssoLogin: () => Promise<void>
  /** 处理SSO回调: 用授权码与 state 换取JWT令牌 */
  handleSSOCallback: (code: string, state?: string) => Promise<void>
  /** 手机号+密码登录(需管理员预先设置密码) */
  passwordLogin: (phone: string, password: string) => Promise<void>
  emailLogin: (email: string, password: string) => Promise<void>
  registerEmail: (params: { address: string; challenge_id: string; verification_code: string; username: string; password: string }) => Promise<void>
  /** 跳转到第三方平台授权页(login 登录 / bind 关联当前账号) */
  thirdPartyLogin: (code: string, intent?: ThirdPartyIntent) => Promise<void>
  /** 处理第三方回调: 登录意图落盘令牌, 绑定意图只返回结果, 首登需补验证联系方式 */
  handleThirdPartyCallback: (code: string, state?: string) => Promise<ThirdPartyCallbackOutcome>
  /** 第三方首登补验证联系方式并建号, 成功后与回调登录一致地落盘登录态 */
  completeThirdPartyRegistration: (
    providerCode: string,
    pendingToken: string,
    params: ThirdPartyRegistrationFormParams
  ) => Promise<void>
  logout: () => Promise<void>
  refreshUser: () => Promise<void>
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

function getUserFromStorage(): User | null {
  if (typeof window === 'undefined') return null
  try {
    const userStr = localStorage.getItem(USER_KEY)
    return userStr ? JSON.parse(userStr) : null
  } catch {
    return null
  }
}

function setUserToStorage(user: User | null): void {
  if (typeof window === 'undefined') return
  if (user) {
    localStorage.setItem(USER_KEY, JSON.stringify(user))
  } else {
    localStorage.removeItem(USER_KEY)
  }
}

/**
 * 会话过期弹窗
 *
 * 令牌过期且刷新失败(长时间未操作)时展示, 明确告知用户已被自动登出。
 * 强制模态: 不提供关闭按钮, 且阻止ESC/点击遮罩关闭, 避免会话已失效仍停留在系统内;
 * 点击「重新登录」跳转应用登录页, 由用户选择登录方式(统一身份认证/手机号),
 * 不再直接跳IdP授权页(避免IdP会话仍有效时被自动带回系统, 用户看不到登录界面)。
 */
function SessionExpiredDialog({ open, onRelogin }: { open: boolean; onRelogin: () => void }) {
  const { t } = useI18n()
  return (
    <Dialog open={open}>
      <DialogContent
        className="sm:max-w-sm"
        showCloseButton={false}
        onEscapeKeyDown={(e) => e.preventDefault()}
        onInteractOutside={(e) => e.preventDefault()}
      >
        <DialogHeader>
          <DialogTitle>{t('auth.expired.title')}</DialogTitle>
          <DialogDescription>
            {t('auth.expired.description')}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button className="w-full cursor-pointer" onClick={onRelogin}>
            {t('auth.callback.signInAgain')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  // 始终以 loading + null 用户开始，避免 SSR/CSR 水合不匹配
  const [user, setUser] = useState<User | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  /** 会话是否已过期(令牌失效): 为true时展示自动登出弹窗 */
  const [sessionExpired, setSessionExpired] = useState(false)
  const router = useRouter()
  const initRef = useRef(false)

  // 强制登出(令牌过期/401): 清除令牌并弹出「长时间未操作自动登出」提示窗
  //
  // 与主动logout的区别: 会话过期属被动场景, IdP 会话可能仍然有效;
  // 但「重新登录」仍先落到应用登录页, 由用户自己选择统一身份认证或手机号,
  // 避免直接跳authorize_url被IdP自动带回系统、用户看不到登录界面。
  // 不设置just_logged_out标记, 避免登录页误判为主动登出。
  //
  // 此处不清空user状态, 以维持当前页面继续渲染(弹窗为强制模态, 阻止继续操作),
  // 由弹窗引导用户重新登录, 避免会话过期后直接整页跳转、用户无从感知原因。
  const forceLogout = useCallback(() => {
    removeToken()
    setUserToStorage(null)
    setSessionExpired(true)
  }, [])

  /** 会话过期弹窗「重新登录」: 跳转应用登录页, 由用户选择登录方式(不直接跳IdP) */
  const relogin = useCallback(() => {
    // 必须同步清空user: AuthGuard 会把"已认证但停留在/login"重定向回首页,
    // 不清空会导致刚跳到登录页又被弹回, 用户看不到登录界面
    removeToken()
    setUser(null)
    setUserToStorage(null)
    setSessionExpired(false)
    router.replace('/login')
  }, [router])

  // 注册认证过期回调，供 fetch.ts 401 拦截器调用
  useEffect(() => {
    onAuthExpired(forceLogout)
  }, [forceLogout])

  const refreshUser = useCallback(async () => {
    try {
      const currentUser = await authApi.getCurrentUser()
      setUser(currentUser)
      setUserToStorage(currentUser)
    } catch {
      const cachedUser = getUserFromStorage()
      if (!cachedUser) {
        removeToken()
        setUser(null)
        setUserToStorage(null)
      }
    } finally {
      setIsLoading(false)
    }
  }, [])

  // 初始化：客户端 mount 后从 localStorage 恢复状态，有 token 时后台校验
  useEffect(() => {
    if (initRef.current) return
    initRef.current = true

    const token = getToken()
    const cachedUser = getUserFromStorage()

    if (token && cachedUser) {
      // 先用缓存用户消除闪烁，再后台校验
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 初始化恢复缓存是合法模式
      setUser(cachedUser)
      refreshUser()
    } else if (token) {
      // 有 token 无缓存，后台获取
      refreshUser()
    } else {
      // 无 token，直接完成 loading
      setIsLoading(false)
    }
  }, [refreshUser])

  /** SSO登录: 从后端获取统一身份认证授权页URL并重定向(失败向上抛出,由登录页展示错误) */
  const ssoLogin = useCallback(async () => {
    // 清除可能残留的第三方授权标记, 避免 OIDC 回调被误判为第三方回调
    sessionStorage.removeItem(THIRD_PARTY_PENDING_KEY)
    const config = await authApi.getSSOConfig()
    if (!config?.authorize_url) {
      throw new Error(translate(resolveClientLocale(), 'auth.error.ssoNotConfigured'))
    }
    // 重定向到统一身份认证授权页, 用户登录后IdP会回调 /callback?code=xxx&state=xxx
    window.location.href = config.authorize_url
  }, [])

  /** 登录成功后统一落盘令牌与用户信息(SSO回调/手机号密码登录共用) */
  const applyLoginResponse = useCallback(async (response: SSOLoginResponse) => {
    setToken(response.access_token)
    setRefreshToken(response.refresh_token)
    // 登录响应已含用户基本信息, 先写入本地状态, 后台再获取完整信息
    const basicUser: User = {
      user_id: response.user_id,
      username: response.username,
      phone: '',
      role: response.role as 'super_admin' | 'admin' | 'user',
      is_active: true,
      display_name: response.display_name,
      avatar: response.avatar,
    }
    setUser(basicUser)
    setUserToStorage(basicUser)
    // 后台获取完整用户信息(含phone等)
    try {
      const fullUser = await authApi.getCurrentUser()
      setUser(fullUser)
      setUserToStorage(fullUser)
    } catch {
      // 获取失败不影响登录(基本信息已足够)
    }
  }, [])

  /** 处理SSO回调: 用授权码与 state 向后端换取JWT令牌 */
  const handleSSOCallback = useCallback(async (code: string, state?: string) => {
    const response: SSOLoginResponse = await authApi.ssoCallback({ code, state })
    await applyLoginResponse(response)
  }, [applyLoginResponse])

  /** 手机号+密码登录 */
  const passwordLogin = useCallback(async (phone: string, password: string) => {
    const response: SSOLoginResponse = await authApi.passwordLogin({ phone, password })
    await applyLoginResponse(response)
  }, [applyLoginResponse])

  const emailLogin = useCallback(async (email: string, password: string) => {
    const response = await authApi.emailLogin(email, password)
    await applyLoginResponse(response)
  }, [applyLoginResponse])

  const registerEmail = useCallback(async (params: {
    address: string; challenge_id: string; verification_code: string; username: string; password: string;
  }) => {
    const response = await authApi.registerEmail(params)
    await applyLoginResponse(response)
  }, [applyLoginResponse])

  /** 跳转第三方平台授权页; 记录平台与意图供 /callback 页面识别 */
  const thirdPartyLogin = useCallback(async (code: string, intent: ThirdPartyIntent = 'login') => {
    const config = await authApi.getThirdPartyAuthorizeUrl(code, intent)
    if (!config?.authorize_url) {
      throw new Error(translate(resolveClientLocale(), 'auth.error.thirdPartyNotConfigured'))
    }
    sessionStorage.setItem(THIRD_PARTY_PENDING_KEY, JSON.stringify({ code, intent }))
    window.location.href = config.authorize_url
  }, [])

  /** 处理第三方回调: 登录意图复用 applyLoginResponse, 绑定意图不替换当前会话 */
  const handleThirdPartyCallback = useCallback(async (
    code: string,
    state?: string
  ): Promise<ThirdPartyCallbackOutcome> => {
    const raw = sessionStorage.getItem(THIRD_PARTY_PENDING_KEY)
    sessionStorage.removeItem(THIRD_PARTY_PENDING_KEY)
    let providerCode = ''
    try {
      providerCode = raw ? (JSON.parse(raw)?.code ?? '') : ''
    } catch {
      providerCode = ''
    }
    if (!providerCode) {
      throw new Error(translate(resolveClientLocale(), 'auth.error.thirdPartyStateMissing'))
    }
    const result = await authApi.thirdPartyCallback(providerCode, {
      code,
      state: state ?? '',
    })
    if ('registration_required' in result) {
      // 首登待补验证: 不落盘任何令牌, 由回调页原地完成联系方式验证后再登录
      return {
        kind: 'registration_required',
        providerCode,
        pendingToken: result.pending_token,
        contactRequirement: result.contact_requirement,
        expiresIn: result.expires_in,
      }
    }
    if ('access_token' in result) {
      await applyLoginResponse(result as ThirdPartyLoginResponse)
      return { kind: 'login' }
    }
    return { kind: 'bind', providerCode: result.provider_code }
  }, [applyLoginResponse])

  /** 第三方首登补验证联系方式并建号: 建号成功后复用登录响应落盘 */
  const completeThirdPartyRegistration = useCallback(async (
    providerCode: string,
    pendingToken: string,
    params: ThirdPartyRegistrationFormParams
  ) => {
    const response = await authApi.completeThirdPartyRegistration(providerCode, {
      pending_token: pendingToken,
      ...params,
    })
    await applyLoginResponse(response)
  }, [applyLoginResponse])

  const logout = useCallback(async () => {
    // 先读取令牌, 本地清理后将无法再获取
    const accessToken = getToken()
    const refreshToken = getRefreshToken()

    // 1.立即清理本地登录态并跳转登录页(不依赖IdP是否可达)
    //    登出标记供登录页展示"已成功登出"提示
    sessionStorage.setItem('just_logged_out', 'true')
    removeToken()
    setUserToStorage(null)
    setUser(null)
    router.replace('/login')

    // 2.异步通知后端将令牌加入黑名单(不阻塞跳转)
    if (accessToken) {
      void fetch(`${API_CONFIG.baseURL}/auth/logout`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${accessToken}`,
          'X-Refresh-Token': refreshToken || '',
        },
      }).catch(() => {
        // 后端登出失败不影响前端登出流程
      })
    }

    // 3.后台尽力清除 IdP 服务端会话(隐藏iframe访问登出页)
    //    本地优先: IdP 清理失败只影响下次SSO是否需要重新认证, 不影响本次登出。
    try {
      const config = await authApi.getSSOConfig()
      if (config.logout_url) {
        const appLoginUrl = `${window.location.origin}/login`
        const iframe = document.createElement('iframe')
        iframe.style.display = 'none'
        iframe.src = `${config.logout_url}${encodeURIComponent(appLoginUrl)}`
        document.body.appendChild(iframe)
        window.setTimeout(() => iframe.remove(), 30000)
      }
    } catch {
      // SSO配置不可用时忽略: 本地登出已完成
    }
  }, [router])

  const isAdmin = user?.role === 'admin' || user?.role === 'super_admin'
  const isSuperAdmin = user?.role === 'super_admin'
  const permissions = useMemo(() => user?.permissions ?? [], [user])
  const organizations = useMemo(() => user?.organizations ?? [], [user])
  const activeOrganization = useMemo(
    () => organizations.find((org) => org.org_id === user?.active_org_id) ?? null,
    [organizations, user?.active_org_id],
  )
  const managedOrganizations = useMemo(
    () => organizations.filter((org) => org.is_manager),
    [organizations],
  )
  const isOrgManager = managedOrganizations.length > 0

  /** 检查权限码：默认检查当前组织(若已切换)或平台作用域 */
  const can = useCallback((code: string, orgId?: string) => {
    if (user?.role === 'super_admin') return true
    const scope = orgId
      ? organizations.find((org) => org.org_id === orgId)
      : activeOrganization
    const codes = scope ? scope.permissions : permissions
    return codes.includes(code)
  }, [user?.role, organizations, activeOrganization, permissions])

  /** 切换当前组织并刷新权限上下文 */
  const switchOrganization = useCallback(async (orgId: string | null) => {
    const access = await authApi.setActiveOrganization(orgId)
    if (!user) return
    const next: User = {
      ...user,
      permissions: access.permissions,
      organizations: access.organizations,
      active_org_id: access.active_org_id,
    }
    setUser(next)
    setUserToStorage(next)
  }, [user])

  return (
    <AuthContext.Provider value={{
      user, isLoading, isAuthenticated: !!user, isAdmin, isSuperAdmin,
      permissions, organizations, activeOrganization, managedOrganizations,
      isOrgManager, can, switchOrganization,
      ssoLogin, handleSSOCallback, passwordLogin, emailLogin, registerEmail,
      thirdPartyLogin, handleThirdPartyCallback, completeThirdPartyRegistration,
      logout, refreshUser,
    }}>
      {children}
      {/* 会话过期(长时间未操作)自动登出弹窗 */}
      <SessionExpiredDialog open={sessionExpired} onRelogin={relogin} />
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
