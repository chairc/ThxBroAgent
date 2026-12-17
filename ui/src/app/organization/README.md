# 组织控制台路由（app/organization）

`/organization` 组织管理入口：组织 owner/admin 使用；平台管理员被重定向到 `/admin`，普通用户回 `/`。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | 以 `Suspense` 包裹并渲染 `OrganizationEntry`；`ORGANIZATION_CONSOLE_ENABLED=on` 时展示独立组织控制台，关闭时组织管理员回退既有 `UserCenter` 组织管理界面，平台管理员展示禁用说明 |

## 依赖边界

- 仅依赖 `@/components/organization/organization-entry`；控制台请求层只用 `@/lib/api/organization`，不请求 `/admin/**`。
- 页面准入依赖 `page.organization.*` 页面码，操作按钮依赖 `org.*` 动作码；前端隐藏不作为后端安全边界。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/components/organization
pnpm exec tsc --noEmit
pnpm lint:i18n
```
