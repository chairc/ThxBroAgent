# 领域标签词表（lib/labels）

会话状态与任务类型的统一标签词表：标签、语义色与图标只在此定义，组件只做渲染，避免多处口径漂移。

## 目录内容

| 文件 | 职责 |
|---|---|
| `session-status.ts` | 会话运行态（`running` / `waiting` / `done` / `idle`）、账本三视图状态标签与语义色、失败优先文案 |
| `task-type.ts` | 任务/线索类型（`worker` / `fork` / `routine` 等）的图标与标签，未知类型回落定时任务 |
| `domain-labels.test.ts` | 上述标签与 `api/memory` 记忆类别标签的中英双语言断言 |

## 模块入口

- 会话状态：`sessionRunLabel` / `deriveSessionRunState` / `resolveSessionStatusMeta` / `resolveLedgerStatusLabel`。
- 任务类型：`TASK_TYPE_CONFIG` / `taskTypeLabel`。

## 依赖边界

- 依赖 `@/lib/api/types`（`SessionStatus`）与 `@/i18n` 字典键；图标只用 `lucide-react`。
- 文案全部来自 `lib.*` 字典域，模块内不写用户可见字面量。

## 验证方式

```bash
pnpm test src/lib/labels
pnpm lint:i18n
```
