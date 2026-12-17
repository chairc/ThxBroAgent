# 平台管理端路由（app/admin）

`/admin` 平台管理页入口，仅平台管理员可进入；组织 owner/admin 被 `AuthGuard` 重定向到 `/organization`（保留查询参数），普通用户回 `/`。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | 以 `Suspense` 包裹并渲染 `SystemManagementPanel`（内部通过 `useSearchParams` 读取 `?tab=` 作为当前视图） |

## 依赖边界

- 仅依赖 `@/components/admin/system-management-panel`，不直接拼请求。
- 导航由左侧管理台树形结构（`components/admin/admin-nav-tree.tsx`）承担；页面内容按 `page.admin.*` 页面码与模块读写码门控，前端隐藏不作为后端安全边界。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/components/admin
pnpm exec tsc --noEmit
pnpm lint:i18n
```
