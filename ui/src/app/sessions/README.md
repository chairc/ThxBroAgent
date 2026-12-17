# 会话路由（app/sessions）

会话相关路由：`/sessions` 兼容重定向，`/sessions/[id]` 会话详情。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | 兼容路由：服务端 `redirect('/')` |
| `[id]/page.tsx` | 会话详情：读取 URL 初始消息等参数，按 `asset.task.read` 门控详情挂载、按 `asset.task.write` 传入只读态，渲染 `SessionDetailView` |

## 依赖边界

- 仅依赖 `@/components/chat/session-detail-view`、`@/components/asset-permission-gate`、`@/hooks/use-asset-permission` 与 `@/lib/api/session`。
- 布局层 `FrontendRouteGuard` 按 `/sessions` 前缀校验 `asset.task.read`；详情内知识库/技能入口另按对话权限门控。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
pnpm lint:i18n
```
