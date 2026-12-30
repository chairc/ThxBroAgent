# 登录路由（app/login）

`/login` 登录页入口，支持统一身份认证（SSO）、手机号密码、邮箱密码登录与受配置控制的注册。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | 登录页容器：持有输入状态、SSO 回调与登出保护，组合品牌区、登录方式标签、登录表单与第三方入口；右上角提供主题/语言切换 |
| `use-login-config.ts` | 登录页配置 Hook：加载登录方式与注册渠道请求、派生可用登录方式与第三方平台 |
| `login-brand-header.tsx` | 登录页品牌区：深浅 LOGO、平台名称与标语行样式映射 |
| `login-mode-tabs.tsx` | 登录方式标签栏（仅一种可用方式时不渲染） |
| `login-forms.tsx` | 统一身份认证面板、手机号与邮箱密码表单及共用 `PasswordInput` |
| `third-party-login.tsx` | 第三方登录入口（无可用平台时不渲染） |
| `email-registration-panel.tsx` | 邮箱注册入口与注册表单流程：字段状态、验证码发送与挑战、1000ms 重发倒计时与注册提交 |
| `page.test.tsx` | 注册方式查询、验证码挑战与登录页文案/交互断言 |
| `login-view.test.tsx` | 标签显隐与切换、品牌区、SSO/手机号/邮箱表单与第三方入口断言 |
| `email-registration-panel.test.tsx` | 注册入口切换、倒计时、提交参数/loading/成功回调与返回登录断言 |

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
