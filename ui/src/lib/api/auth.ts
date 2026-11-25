import { get, post, getCurrentCallbackUri } from "./fetch";
import type {
  User,
  AuthConfig,
  SSOConfigResponse,
  SSOCallbackParams,
  PasswordLoginParams,
  SSOLoginResponse,
  RefreshTokenParams,
  RefreshTokenResponse,
} from "./types";

export const authApi = {
  /** 获取当前启用的登录方式(免鉴权,登录页渲染用) */
  getLoginMethods: (): Promise<AuthConfig> => {
    return get<AuthConfig>("/auth/login-methods");
  },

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
};
