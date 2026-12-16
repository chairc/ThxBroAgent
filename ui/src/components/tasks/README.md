# 任务总览（components/tasks）

`/tasks` 任务账本总览页的展示组件。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `task-ledger-view.tsx` | 任务总览视图：按 `asset.task.overview.read` 门控，无读码不订阅 `useTaskLedger`（零请求）并提示无权限；只读展示进行中/最近完成/工作产物 |
| `session-status-badge.tsx` | 会话状态徽标（账本三视图共用） |
| `task-ledger-view.test.tsx` | 门控断言：无读码不请求并提示、有读码拉取账本 |

## 依赖边界

- 依赖 `@/hooks/use-task-ledger`、`@/hooks/use-asset-permission`、`@/components/asset-permission-gate`、`@/lib/api`。
- 只读页面，不提供写操作。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
```
