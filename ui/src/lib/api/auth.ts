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

import { del, get, getApiBaseUrl, post, put, getCurrentCallbackUri } from "./fetch";
import type {
  User,
  UserAccess,
  OrganizationAccess,
  AuthConfig,
  SSOConfigResponse,
  SSOCallbackParams,
  PasswordLoginParams,
  SSOLoginResponse,
  RefreshTokenParams,
  RefreshTokenResponse,
  ThirdPartyAuthorizeResponse,
  ThirdPartyLoginResponse,
  ThirdPartyCallbackResult,
  ThirdPartyBinding,
  ThirdPartyRegistrationChallengeParams,
  ThirdPartyCompleteRegistrationParams,
  RegistrationMethods,
  RegistrationChallenge,
  AccountDeletionPreview,
  AccountDeletionAccepted,
  AccountDeletionRequestParams,
  AccountDeletionCancelParams,
} from "./types";

export const authApi = {
  /** 获取当前启用的登录方式(免鉴权,登录页渲染用) */
  getLoginMethods: (): Promise<AuthConfig> => {
    return get<AuthConfig>("/auth/login-methods");
  },

  getRegistrationMethods: (): Promise<RegistrationMethods> =>
    get<RegistrationMethods>("/auth/registration-methods"),

  requestRegistrationChallenge: (params: {
    channel: 'email'; address: string;
  }): Promise<RegistrationChallenge> =>
    post<RegistrationChallenge>("/auth/registration/challenges", params),

  registerEmail: (params: {
    address: string; challenge_id: string; verification_code: string; username: string; password: string;
  }): Promise<SSOLoginResponse> => post<SSOLoginResponse>("/auth/register", params),

  emailLogin: (email: string, password: string): Promise<SSOLoginResponse> =>
    post<SSOLoginResponse>("/auth/email-login", { email, password }),

  /** 获取SSO配置(OIDC授权页URL和回调地址)
   *
   * 内外网双域名部署时携带callback_uri上报当前Origin,
   * 后端据此匹配回调白名单并选择对应issuer(公网来源→公网issuer)
   */
  getSSOConfig: (): Promise<SSOConfigResponse> => {
    const params =
      typeof window !== "undefined"
        ? { callback_uri: getCurrentCallbackUri() }
        : undefined;
    return get<SSOConfigResponse>("/auth/sso/config", params);
  },

  /** SSO登录回调: 将OIDC授权码与state发送到后端换取JWT令牌 */
  ssoCallback: (params: SSOCallbackParams): Promise<SSOLoginResponse> => {
    return post<SSOLoginResponse>("/auth/sso/callback", params);
  },

  /** 手机号+密码登录(需管理员预先设置密码) */
  passwordLogin: (params: PasswordLoginParams): Promise<SSOLoginResponse> => {
    return post<SSOLoginResponse>("/auth/login", params);
  },

  /** 获取当前登录用户信息 */
  getCurrentUser: (): Promise<User> => {
    return get<User>("/auth/me");
  },

  /** 获取当前用户已加入组织 */
  listMyOrganizations: (): Promise<OrganizationAccess[]> => {
    return get<OrganizationAccess[]>("/auth/organizations");
  },

  /** 切换当前组织(null 表示回到平台作用域) */
  setActiveOrganization: (orgId: string | null): Promise<UserAccess> => {
    return put<UserAccess>("/auth/active-organization", { org_id: orgId });
  },

  /** 刷新令牌 */
  refreshToken: (params: RefreshTokenParams): Promise<RefreshTokenResponse> => {
    return post<RefreshTokenResponse>("/auth/refresh", params);
  },

  /** 获取第三方平台授权地址(intent=login 公开; intent=bind 需登录) */
  getThirdPartyAuthorizeUrl: (
    code: string,
    intent: "login" | "bind"
  ): Promise<ThirdPartyAuthorizeResponse> => {
    const params: Record<string, string> = { intent };
    if (typeof window !== "undefined") {
      params.callback_uri = getCurrentCallbackUri();
    }
    return get<ThirdPartyAuthorizeResponse>(`/auth/third-party/${code}/authorize`, params);
  },

  /** 第三方授权回调: 由 /callback 页面上报授权码与 state */
  thirdPartyCallback: (
    providerCode: string,
    params: {
      code: string;
      state: string;
    }
  ): Promise<ThirdPartyCallbackResult> => {
    return post<ThirdPartyCallbackResult>(
      `/auth/third-party/${providerCode}/callback`,
      params
    );
  },

  /** 第三方首次注册: 向待验证的联系方式发送验证码(不建号、不签发令牌) */
  requestThirdPartyRegistrationChallenge: (
    params: ThirdPartyRegistrationChallengeParams
  ): Promise<RegistrationChallenge> => {
    return post<RegistrationChallenge>("/auth/third-party/registration/challenges", params);
  },

  /** 第三方首次注册: 验证联系方式并在同一事务内建号登录 */
  completeThirdPartyRegistration: (
    providerCode: string,
    params: ThirdPartyCompleteRegistrationParams
  ): Promise<ThirdPartyLoginResponse> => {
    return post<ThirdPartyLoginResponse>(
      `/auth/third-party/${providerCode}/complete-registration`,
      params
    );
  },

  /** 查询当前用户已关联的第三方账号 */
  listThirdPartyBindings: (): Promise<{ bindings: ThirdPartyBinding[] }> => {
    return get<{ bindings: ThirdPartyBinding[] }>("/auth/third-party/bindings");
  },

  /** 解绑第三方账号 */
  unbindThirdParty: (bindingId: string): Promise<{ removed: boolean }> => {
    return del<{ removed: boolean }>(`/auth/third-party/bindings/${bindingId}`);
  },

  /** 注销影响预览(需登录): 资产处置清单、可用再验证方式与恢复期 */
  getAccountDeletionImpact: (): Promise<AccountDeletionPreview> => {
    return get<AccountDeletionPreview>("/auth/account-deletion/impact");
  },

  /** 注销确认: 向当前账户已验证邮箱发送一次性验证码 */
  requestAccountDeletionChallenge: (): Promise<RegistrationChallenge> => {
    return post<RegistrationChallenge>("/auth/account-deletion/challenges", {});
  },

  /** 提交注销申请(再验证通过后立即冻结账户, 恢复期内可取消) */
  requestAccountDeletion: (params: AccountDeletionRequestParams): Promise<AccountDeletionAccepted> => {
    return post<AccountDeletionAccepted>("/auth/account-deletion", params);
  },

  /** 恢复期重新发送验证码(公开入口, 响应形态固定) */
  requestAccountDeletionRecoveryChallenge: (email: string): Promise<RegistrationChallenge> => {
    return post<RegistrationChallenge>("/auth/account-deletion/recovery-challenges", { email });
  },

  /** 恢复期内取消注销并恢复账户(公开入口, 需再验证) */
  cancelAccountDeletion: (params: AccountDeletionCancelParams): Promise<{ cancelled: boolean }> => {
    return post<{ cancelled: boolean }>("/auth/account-deletion/cancel", params);
  },

  /**
   * 尽力而为地通知后端注销令牌(本地登出已完成后调用)
   *
   * 显式传入本地清理前读取的访问令牌/刷新令牌; 使用原生 fetch 避免触发
   * 401 自动刷新或跳转逻辑; 后端不可达时静默忽略, 不影响前端登出流程。
   */
  logout: async (params: {
    accessToken: string;
    refreshToken?: string | null;
  }): Promise<void> => {
    try {
      await fetch(`${getApiBaseUrl()}/auth/logout`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${params.accessToken}`,
          "X-Refresh-Token": params.refreshToken || "",
        },
      });
    } catch {
      // 后端登出失败不影响前端登出流程
    }
  },
};
