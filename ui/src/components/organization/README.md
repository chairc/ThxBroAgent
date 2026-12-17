# 组织控制台组件（organization）

独立于 `admin` 体系的组织管理组件：`/organization` 路由的入口、控制台外壳、分区导航与成员 / 角色 / 权限视图。

## 模块

| 文件 | 职责 |
| --- | --- |
| `organization-entry.tsx` | 路由入口：组织管理员在控制台开关关闭时渲染既有组织管理界面（UserCenter 组织模式，样式不变），开关开启或平台管理员访问时渲染组织控制台 |
| `organization-console.tsx` | 控制台外壳：可管理组织切换、`?view=` 分区、功能开关关闭时的禁用说明；成员移除与角色删除按 `org.*` 动作码显隐；审计分区读取 `/organization/**/authz-audit` |
| `organization-navigation.ts` | 分区模型：`overview/members/roles/permissions/audit`、`page.organization.*` 页面码映射与不可见分区回退 |
| `organization-navigation.test.ts` | 导航断言：非法值回退、页面码过滤、分区与页面码一一对应 |
| `organization-console.test.tsx` | 外壳断言：仅请求 `/organization/**`、成员/权限分区数据、权限列表不含平台码、开关关闭零请求 |
| `organization-entry.test.tsx` | 入口断言：开关关闭时组织管理员走既有界面、开启时走控制台、平台管理员始终走控制台 |

## 动效与交互

- `?view=` 分区切换时对内容区播放 `playContentEnter`，与后台其他子视图及前台路由切换使用同一入场关键帧与时长 token；动效关闭时瞬时切换。
- 成员/角色/权限/审计列表容器与空态在动效开启时追加 `motion-fade-up`，列表项追加 `motion-list-item` 并按 `--motion-index`（封顶 7）设置逐项延迟。

## 边界

- 请求层只用 `@/lib/api/organization`，不 import `lib/api/admin.ts`，也不请求 `/admin/**`。
- 页面准入依赖 `page.organization.*`，按钮依赖 `org.*` 动作码；前端隐藏不作为权限边界。
- 样式复用通用 UI 组件；不复用 admin 路由守卫或 admin 页面容器。
- 权限目录只展示服务端白名单结果，并在客户端再次剔除 `admin.*` / `page.admin.*`。
