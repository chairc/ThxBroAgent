# 会话运行态与事件派生（lib/session）

把后端 SSE 事件归一化、拼接成时间线，并派生出「当前这一轮在做什么」的只读状态。全部为纯函数，除 `session-completion` 使用 `localStorage` 记账外无副作用。

## 目录内容

| 文件 | 职责 |
|---|---|
| `session-events.ts` | SSE 事件归一化与合并、流式去重（`appendEventWithStreaming` 按心跳替换/同类合并/is_final 跨 title 替换拆为具名辅助函数）、时间线构建、附件/文件/错误动作解析、计划提取、时长与时间戳格式化；时间线按事件类型分派到独立 handler（消息/步骤/工具/技能/错误），共享 `TimelineState` 上下文；心跳按结构化 `is_heartbeat` 过滤并保留文案前缀兜底（含直答中英心跳），最终答案跨 `title` 原位替换同类流式消息；助手交付附件按轮次隔离（历史轮次已出卡的同路径文件不再重复展示）；助手消息的 `model_id/model_name/model_scope` 原样透传到时间线（供模型徽标） |
| `session-completion.ts` | 「后台完成未查看」会话记账（`localStorage`，含订阅与上限淘汰） |
| `session-dispatch-state.ts` | 运行中派活入口可见性判定（只依赖会话状态与是否已有轮次）、运行中发送是否需要先打断当前轮 |
| `send-queue.ts` | 本地发送队列的阶段推进规则（idle / awaiting-start / running），供 `@/hooks/use-session-send-queue` 串行派发 |
| `wait-status.ts` | 等待原因可见化：阶段 · 正在做什么 · 已等待多久，含卡住阈值；按事件类型分派累计轮次状态（`findRoundStart` / `RoundState` / 阶段与动作解析函数） |
| `completion-check.ts` | 完成核对事件（warn）汇总：未完成项与跳转目标 |
| `delivery-evidence.ts` | 交付凭据：当前轮次的步骤 / 工具 / 文件汇总与一句话摘要 |
| `session-events.test.ts` | 事件排队描述、时长格式化、回显去重与心跳流式断言 |
| `session-events-timeline.test.ts` | `eventsToTimeline` / `getLatestPlanFromEvents` 按事件类别的现状断言（消息/步骤/工具/交付附件/技能/错误/未知事件与旧载荷降级） |
| `wait-status.test.ts` | 等待状态阶段判定、等待/执行动作、旧载荷降级、进展重置与卡住阈值断言 |
| `send-queue.test.ts` / `session-dispatch-state.test.ts` | 队列阶段推进与打断判据的纯函数断言 |

## 模块入口

- 事件与时间线：`normalizeEvents` / `appendServerEvent` / `eventsToTimeline` / `getLatestPlanFromEvents`（`session-events.ts`）。
- 轮次状态：`deriveWaitStatus`、`latestCompletionCheck`、`deriveDeliveryEvidence`、`deriveDispatchVisibility`、`shouldInterruptBeforeSend`。
- 发送队列阶段：`nextSendQueuePhase`（`send-queue.ts`；队列状态与派发在 `@/hooks/use-session-send-queue`）。

## 依赖边界

- 依赖 `@/lib/api/types` 的事件与会话类型、`@/i18n` 文案。
- `wait-status.ts` 复用 `@/components/chat/tool-use/utils` 的工具名文案（既有耦合）。
- 不改后端完成判定、不重算完成度文本，只做呈现层汇总。

## 验证方式

```bash
pnpm test src/lib/session
pnpm exec tsc --noEmit
```

`session-events.ts` 按事件身份和同文顺序一次确认一条本地消息。历史附件绑定文件 ID，未同步版本才按路径补全。`session-events.test.ts` 覆盖恢复锚点和刷新顺序；`session-events-timeline.test.ts` 覆盖时间线各事件类别与旧载荷降级。

文件 ID 可独立匹配没有路径的历史附件。
