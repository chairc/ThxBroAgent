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

/**
 * 登录页文案(zh-CN 译文)
 *
 * 文案逐字复制改造前的中文字面量, 保证关闭态输出与现状一致。
 */
export const auth = {
  'auth.tab.sso': '统一身份认证',
  'auth.tab.password': '手机号登录',
  'auth.tab.email': '邮箱登录',
  'auth.tab.aria': '登录方式',
  'auth.processing': '正在完成登录...',
  'auth.loggedOut': '您已成功登出，请选择登录方式重新登录',
  'auth.sso.description': '使用企业统一身份认证（OIDC）登录，已完成认证时将自动返回系统。',
  'auth.sso.redirecting': '正在跳转...',
  'auth.sso.submit': '统一身份认证登录',
  'auth.sso.recommended': '推荐使用，无需额外记忆系统密码',
  'auth.password.phoneLabel': '手机号',
  'auth.password.phonePlaceholder': '请输入11位手机号',
  'auth.password.passwordLabel': '密码',
  'auth.password.passwordPlaceholder': '请输入登录密码',
  'auth.password.show': '显示密码',
  'auth.password.hide': '隐藏密码',
  'auth.password.submit': '登录',
  'auth.password.submitting': '登录中...',
  'auth.password.hint': '密码由管理员初始化，忘记密码请联系系统管理员',
  'auth.email.emailLabel': '邮箱地址',
  'auth.email.emailPlaceholder': '请输入邮箱地址',
  'auth.registration.open': '创建账号',
  'auth.registration.title': '创建您的账号',
  'auth.registration.resendAfter': '{seconds} 秒后可重新发送',
  'auth.registration.sendCode': '发送验证码',
  'auth.registration.code': '验证码',
  'auth.registration.username': '用户名',
  'auth.registration.password': '密码（至少 8 位）',
  'auth.registration.submit': '创建账号',
  'auth.registration.backToSignIn': '返回登录',
  'auth.noMethod': '当前未启用任何登录方式，请联系超级管理员配置',
  'auth.terms': '登录即表示您已阅读并同意平台使用规范',
  'auth.error.invalidPhone': '请输入正确的11位手机号',
  'auth.error.passwordRequired': '请输入登录密码',
  'auth.error.generic': '登录失败, 请稍后重试',
  'auth.error.ssoFailed': '跳转统一身份认证登录页失败, 请检查网络或稍后重试',
  'auth.error.ssoFailedDetail': '跳转统一身份认证登录页失败: {detail}',
  'auth.error.ssoCallback': 'SSO登录失败',
  'auth.callback.success': '登录成功',
  'auth.callback.failedTitle': '登录失败',
  'auth.callback.missingCode': '未收到授权码, 请重新登录',
  'auth.callback.signInAgain': '重新登录',
  'auth.expired.title': '登录已过期',
  'auth.expired.description': '长时间未操作, 系统已自动登出。请重新登录后继续使用。',
  'auth.error.ssoNotConfigured': 'SSO未配置: 后端未返回授权页地址',
  'auth.thirdParty.divider': '或使用第三方账号',
  'auth.thirdParty.continueWith': '使用 {provider} 继续',
  'auth.error.thirdPartyFailed': '跳转第三方登录失败, 请稍后重试',
  'auth.error.thirdPartyFailedDetail': '跳转第三方登录失败: {detail}',
  'auth.error.thirdPartyNotConfigured': '第三方登录未配置: 后端未返回授权页地址',
  'auth.error.thirdPartyStateMissing': '第三方登录状态缺失, 请重新发起',
  'auth.thirdPartyRegistration.title': '验证联系方式以完成注册',
  'auth.thirdPartyRegistration.description': '这是您首次使用该平台登录，验证邮箱后即可创建账号。',
  'auth.thirdPartyRegistration.phoneUnavailable':
    '该平台要求手机号验证，但手机验证方式已停用。请联系超级管理员或改用其他登录方式。',
  'auth.thirdPartyRegistration.emailLabel': '邮箱地址',
  'auth.thirdPartyRegistration.sendCode': '发送验证码',
  'auth.thirdPartyRegistration.resendAfter': '{seconds} 秒后可重新发送',
  'auth.thirdPartyRegistration.codeLabel': '验证码',
  'auth.thirdPartyRegistration.username': '用户名',
  'auth.thirdPartyRegistration.password': '密码（至少 8 位）',
  'auth.thirdPartyRegistration.submit': '创建账号并登录',
  'auth.thirdPartyRegistration.submitting': '正在创建账号...',
  'auth.thirdPartyRegistration.success': '账号创建成功',
  'auth.thirdPartyRegistration.backToSignIn': '返回登录',
  'auth.recovery.title': '恢复账号',
  'auth.recovery.description': '输入已注销账号的已验证邮箱，在恢复期内取消注销。',
  'auth.recovery.emailLabel': '邮箱地址',
  'auth.recovery.codeLabel': '验证码',
  'auth.recovery.sendCode': '发送验证码',
  'auth.recovery.resendAfter': '{seconds} 秒后可重新发送',
  'auth.recovery.requestedHint': '若该账号处于待注销状态，验证码将发送至其已验证邮箱。',
  'auth.recovery.submit': '恢复账号',
  'auth.recovery.submitting': '正在恢复...',
  'auth.recovery.successDescription': '账号已恢复启用。此前的登录已失效，请重新登录。',
  'auth.recovery.backToSignIn': '前往登录',
  'auth.recovery.failed': '恢复失败，请检查邮箱或验证码后重试。',
} as const
