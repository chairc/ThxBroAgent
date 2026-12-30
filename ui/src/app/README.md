# 页面路由（app）

Next.js App Router 路由入口，仅做页面装配，业务逻辑在 `@/components` 与 `@/providers`。

## 目录内容

| 文件 / 目录 | 职责 |
| --- | --- |
| `layout.tsx` | 根布局：消费 `lib/api/server-ui-config` 的服务端配置读取结果注入品牌与语言，挂载 `RootLayoutClient` |
| `layout-client.tsx` | Provider 装配、`AuthGuard` 身份路由守卫与布局层 `FrontendRouteGuard` |
| `template.tsx` | 路由切换入场动效容器（`motion-route`） |
| `globals.css` | 全局样式、Tailwind 4 主题变量与动效 token / `motion-*` 工具类 |
| `page.tsx` | 会话主页（新建任务对话 + 侧栏），按 `asset.task.*` 与对话内知识库/技能权限门控 |
| `layout-client.test.tsx` | 路由守卫断言：公开路径、登录重定向、`/admin` 与 `/organization` 身份跳转 |
| `<路由>/page.tsx` | login / callback / recovery / sessions / tasks / knowledge / library / drive / skills / bots / automation / services / organization / admin 各页面入口 |

## 路由与资产权限门控

| 路由 | 组件 | 权限门控 |
| --- | --- | --- |
| `/` | `page.tsx` + `components/chat/*` | 读码不满足 `asset.task.read` 提示无权限；无 `asset.task.write` 禁用输入并提示只读、隐藏推荐问题；对话内知识库/技能另按 `asset.library.knowledge.*` / `asset.skill.*` 三态门控 |
| `/sessions/[id]` | `sessions/[id]/page.tsx` → `SessionDetailView` | 无 `asset.task.read` 不挂载详情；无 `asset.task.write` 以 `readOnly` 只读态展示；对话内知识库/技能选择与技能提炼另按 `asset.library.knowledge.*` / `asset.skill.*` 门控 |
| `/tasks` | `tasks/page.tsx` → `TaskLedgerView` | `asset.task.overview.read`（只读） |
| `/automation` | `automation/page.tsx` → `TaskManagementPanel` | `asset.automation.read` / `asset.automation.write` |
| `/knowledge`、`/library` | `knowledge/page.tsx`、`library/page.tsx` | `asset.library.knowledge.*` / `asset.library.drive.*` |
| `/skills` | `skills/page.tsx` → `SkillManager` | `asset.skill.read` / `asset.skill.write` |
| `/bots` | `bots/page.tsx` | `asset.bot.read` / `asset.bot.write` |
| `/services` | `services/page.tsx` → `MyServices` | `asset.mcp.*` / `asset.a2a.*`（按标签门控） |

> 布局层 `FrontendRouteGuard`（[layout-client.tsx](./layout-client.tsx)）按当前路径统一执行上表路由访问控制：缺少对应读码时不挂载页面子节点并提示无权限，覆盖直接输入 URL、前进后退与快捷键跳转；页面组件内的门控保留作二次防护。以上门控按方案 A 仅作 UI 控制，不替代后端接口鉴权；业务接口仍由登录 + owner/ACL 校验。

## 依赖边界

- 页面仅依赖 `@/components/*` 与 `@/providers/*`，不直接拼请求。
- 用户可见文案全部来自 `@/i18n`。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
pnpm lint:i18n
```
