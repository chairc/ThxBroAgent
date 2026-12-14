# 组织控制台组件（organization）

独立于 `admin` 体系的组织控制台：`/organization` 路由的外壳、分区导航与成员 / 角色 / 权限视图。

## 模块

| 文件 | 职责 |
| --- | --- |
| `organization-console.tsx` | 控制台外壳：可管理组织切换、`?view=` 分区、功能开关关闭时的禁用说明；成员移除与角色删除按 `org.*` 动作码显隐；审计分区读取 `/organization/**/authz-audit` |
| `organization-navigation.ts` | 分区模型：`overview/members/roles/permissions/audit`、`page.organization.*` 页面码映射与不可见分区回退 |
| `organization-navigation.test.ts` | 导航断言：非法值回退、页面码过滤、分区与页面码一一对应 |
| `organization-console.test.tsx` | 外壳断言：仅请求 `/organization/**`、成员/权限分区数据、权限列表不含平台码、开关关闭零请求 |

## 边界

- `/organization` 是组织 owner/admin 的独立管理入口：不渲染会话侧栏，全屏复用管理台样式，并提供「返回前台」；AuthGuard 禁止其进入 `/admin`，平台管理员访问 `/organization` 会回到 `/admin`。
- 请求层只用 `@/lib/api/organization`，不 import `lib/api/admin.ts`，也不请求 `/admin/**`。
- 页面准入依赖 `page.organization.*`，按钮依赖 `org.*` 动作码；前端隐藏不作为权限边界。
- 样式复用通用 UI 组件；不复用 admin 路由守卫或 admin 页面容器。
- 权限目录只展示服务端白名单结果，并在客户端再次剔除 `admin.*` / `page.admin.*`。
- 功能开关关闭时展示禁用说明并返回首页，不再引导回 `/admin`。
