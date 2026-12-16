# 前台访问控制纯逻辑（lib/access）

前台路由 → asset 读权限码的映射与判定纯函数，供布局路由门控与快捷键过滤复用。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `frontend-route-access.ts` | `FRONTEND_ROUTE_RULES`：前台路径到 asset 读码的规则表（`/`、`/sessions`、`/tasks`、`/automation`、`/knowledge`、`/library`、`/skills`、`/bots`、`/services`，满足任一读码即可）；`resolveFrontendRouteAccess` / `canAccessFrontendRoute` |
| `frontend-route-access.test.ts` | 规则解析与访问判定断言（根路径精确匹配、任一读码、管理台/公共页/未知路径不受约束） |

## 依赖边界

- 纯函数，无 React 依赖；不导入 `@/app`、`@/providers`。
- 仅用于前台 UI 入口与页面访问控制，不替代后端接口鉴权。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
```
