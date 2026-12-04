import { del, get, post, getCurrentCallbackUri } from "./fetch";
import type {
  User,
  AuthConfig,
  SSOConfigResponse,
  SSOCallbackParams,
  PasswordLoginParams,
  SSOLoginResponse,
  RefreshTokenParams,
  RefreshTokenResponse,
  ThirdPartyAuthorizeResponse,
  ThirdPartyLoginResponse,
  ThirdPartyBindResponse,
  ThirdPartyBinding,
  RegistrationMethods,
  RegistrationChallenge,
} from "./types";

export const authApi = {
  /** 获取当前启用的登录方式(免鉴权,登录页渲染用) */
  getLoginMethods: (): Promise<AuthConfig> => {
    return get<AuthConfig>("/auth/login-methods");
  },

  getRegistrationMethods: (): Promise<RegistrationMethods> =>
    get<RegistrationMethods>("/auth/registration-methods"),

  requestRegistrationChallenge: (address: string): Promise<RegistrationChallenge> =>
    post<RegistrationChallenge>("/auth/registration/challenges", { channel: "email", address }),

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
  ): Promise<ThirdPartyLoginResponse | ThirdPartyBindResponse> => {
    return post<ThirdPartyLoginResponse | ThirdPartyBindResponse>(
      `/auth/third-party/${providerCode}/callback`,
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
};
