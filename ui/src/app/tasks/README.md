# 任务总览路由（app/tasks）

`/tasks` 任务账本总览页入口（只读）。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | 渲染 `TaskLedgerView`（跨会话聚合进行中/最近完成/工作产物，按 `asset.task.overview.read` 门控） |

## 依赖边界

- 仅依赖 `@/components/tasks/task-ledger-view`。
- 页面访问受 `FrontendRouteGuard`（`asset.task.overview.read`）与组件内门控保护；`TASK_LEDGER_ENABLED=off` 时入口隐藏、接口按不存在处理。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/components/tasks
pnpm exec tsc --noEmit
pnpm lint:i18n
```
