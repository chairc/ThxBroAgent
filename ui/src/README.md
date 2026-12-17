# ui/src（前端源码根）

Next.js App Router 前端源码，按 `app / components / lib / hooks / providers / i18n / config / types` 组织；各子目录均维护独立 README。

## 目录内容

| 路径 | 职责 |
| --- | --- |
| `app/` | App Router 页面、根布局、身份路由守卫与 `FrontendRouteGuard`，见 [app/README.md](./app/README.md) |
| `components/` | 按业务域分组的组件与权限门控组件，见 [components/README.md](./components/README.md) |
| `lib/` | 纯逻辑层：API 客户端、SSE 归一化、访问控制、格式化与偏好，见 [lib/README.md](./lib/README.md) |
| `hooks/` | 会话、界面交互与权限 Hooks，见 [hooks/README.md](./hooks/README.md) |
| `providers/` | 认证、会话、项目、主题、动效与应用设置 Provider，见 [providers/README.md](./providers/README.md) |
| `i18n/` | 双语字典、翻译/格式化、语言 Provider 与解析，见 [i18n/README.md](./i18n/README.md) |
| `config/app.config.ts` | 推荐问题与 SSO 路由常量，见 [config/README.md](./config/README.md) |
| `types/` | 第三方库与桌面壳全局类型补充，见 [types/README.md](./types/README.md) |
| `test-setup.ts` | Vitest 全局测试初始化（Testing Library 匹配器与浏览器 API 桩） |

## 依赖边界

- 页面与组件不直接拼请求 URL，统一经 `@/lib/api/*`。
- 用户可见文案统一来自 `@/i18n`；纯逻辑通过 `translate()` + `resolveClientLocale()` 获取文案。
- 权限门控使用 `useAuth().can` 与 `useAssetPermission` / `AssetPermissionGate` / `FrontendRouteGuard`，前端门控不替代后端鉴权。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
pnpm lint:i18n
```
