/**
 * 应用配置文件
 * 用于存储应用的静态配置数据
 */

/**
 * 推荐问题/任务配置
 */
export const suggestedQuestions = [
  '请介绍下你自己，具备哪些核心能力，能够帮我处理哪些工作，在办公场景下我们要怎么合作。',
  '你有哪些mcp，你可以通过这些mcp为我做些什么，我能通过这些mcp分析得到哪些数据辅助我的生产决策？',
] as const

/**
 * SSO单点登录配置
 *
 * 前端SSO流程:
 * 1. 用户未登录时跳转 /login, 页面从后端 /auth/sso/config 获取统一身份认证授权页URL
 * 2. 重定向到授权页, 用户登录后IdP回调 /callback?code=xxx&state=xxx
 * 3. /callback 页面将code与state发送到后端 /auth/sso/callback 换取JWT
 * 4. 前端存储JWT, 跳转首页
 *
 * 注: 授权页URL和回调地址均由后端统一管理(配置在core/config.py),
 *     前端仅做重定向和code/state传递, 不硬编码IdP地址, 便于环境切换。
 */
export const SSO_CONFIG = {
  /** SSO回调页路由(IdP重定向回前端的页面) */
  callbackPath: '/callback',
  /** 登录页路由 */
  loginPath: '/login',
} as const

