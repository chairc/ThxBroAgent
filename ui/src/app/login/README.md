# 登录路由（app/login）

`/login` 登录页入口，支持统一身份认证（SSO）、手机号密码、邮箱密码登录与受配置控制的注册。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | 登录页：按后端登录/注册方式配置渲染对应入口；支持 SSO 跳转与登录页内 OIDC 回调处理、邮箱注册验证码流程、第三方登录入口；展示后台配置的品牌与登录页标语行，右上角提供主题/语言切换 |
| `page.test.tsx` | 注册方式查询、验证码挑战与登录页文案/交互断言 |

## 依赖边界

- 依赖 `@/providers/auth-provider`、`@/lib/api/auth`、`@/providers/app-settings-provider`、`@/components/toggles/*` 与 `@/i18n`。
- 公开路径；已登录用户访问 `/login` 会被 `AuthGuard` 重定向回首页。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/app/login
pnpm exec tsc --noEmit
pnpm lint:i18n
```
