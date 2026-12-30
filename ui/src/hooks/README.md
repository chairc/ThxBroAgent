# 会话与交互 Hooks（hooks）

页面与组件复用的 React Hooks，按职责分为会话运行、界面交互与权限门控三类。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `use-asset-permission.ts` | 前台 asset 类读/写权限码判定（`useAssetPermission(readCode, writeCode?)`），沿用 `useAuth().can` 的平台/当前组织作用域语义，仅用于 UI 门控 |
| `use-sessions.ts` | 会话列表 Hook（re-export `SessionsProvider` 的 `useSessions`，保持既有导入路径） |
| `use-session-detail.ts` | 会话详情加载与事件合并，附件同步通过 `upsertSessionFile` 按编号更新，缺失编号时保留临时路径匹配；状态类事件处理委派给 `session-detail-status-events.ts` |
| `session-detail-status-events.ts` | 状态类 SSE 事件（step/tool/queued/wait/done/error）到会话状态、流式标记、终局通知与文件补拉副作用的具名处理器，上下文显式注入便于单测 |
| `use-session-send-queue.ts` | 会话发送队列：排队条目状态与本地偏好 |
| `use-task-ledger.ts` | 任务账本只读聚合数据（按 `asset.task.overview.read` 门控后调用） |
| `use-chat-flow-prefs.ts` | 对话流偏好（文件修改过程、运行中发送方式、执行过程展示）读写与订阅 |
| `use-chat-model-selection.ts` | 聊天模型选择的本地记忆（按 `session_id` 持久化） |
| `use-model-favorites.ts` | 模型收藏列表读写与变更广播 |
| `use-execution-history.ts` | 执行历史视图共用筛选/轮询/删除刷新，筛选变化与卸载使旧查询失效 |
| `use-refresh.ts` | 手动刷新统一入口：并发守卫 + 动效开启时的最短反馈时长 |
| `use-ui-features.ts` | 前端功能开关快照（`GET /api/app-config/features`，失败静默回落默认值） |
| `use-shortcut-bindings.ts` | 快捷键绑定读取与实时同步 |
| `use-theme-transition.ts` | 主题切换过渡（动效开启时交叉淡化） |
| `use-theme-style.ts` | 主题风格切换过渡：属性写入放在 View Transitions 回调内同步完成，状态广播走 `flushSync` |
| `use-panel-menu.ts` | 左侧面板指针悬停状态判定 |
| `use-horizontal-overflow.ts` | 横向滚动溢出检测与滚动步长计算 |
| `use-row-selection.ts` | 表格多选状态（已选 id 集合与操作方法） |
| `use-hydrated.ts` / `use-mobile.ts` | 客户端水合标记与响应式断点判定（`useIsMobile` / `useIsWideScreen`） |
| `use-execution-history.test.ts` / `use-row-selection.test.ts` / `use-session-send-queue.test.ts` / `use-theme-style.test.tsx` / `session-detail-status-events.test.ts` | 对应 Hook 与状态事件处理器单元测试 |

## 依赖边界

- 仅依赖 `@/lib/*`、`@/providers/*`、`@/i18n` 与 React，不直接渲染业务 UI。
- 权限判定不在此层展开实现细节，统一转调 `useAuth().can`。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/hooks
pnpm exec tsc --noEmit
pnpm lint:i18n
```
