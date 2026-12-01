# 聊天输入与群协作（lib/chat）

聊天输入框与群聊面板共用的纯逻辑：未发送草稿的本机保存、群成员本轮运行状态汇总。

## 目录内容

| 文件 | 职责 |
|---|---|
| `chat-draft.ts` | 会话草稿（仅本机 `localStorage`）：按会话读写与清除、长度上限截断、异常静默降级 |
| `group-collaboration.ts` | 从小轮次事件派生群成员运行状态、轮次序号与整体进度 |

## 模块入口

- 草稿：`readChatDraft` / `writeChatDraft` / `clearChatDraft`（`CHAT_DRAFT_MAX_LENGTH` 为单会话上限）。
- 群协作：`buildGroupCollaboration(events, members)`。

## 依赖边界

- 依赖 `@/lib/api/types`、`@/lib/api/bots`（群成员类型）与 `@/i18n`。
- 草稿不落库、不上传、不跨设备；不得在此模块发起请求。

## 验证方式

```bash
pnpm exec tsc --noEmit
```
