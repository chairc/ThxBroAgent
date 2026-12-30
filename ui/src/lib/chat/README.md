# 聊天输入与群协作（lib/chat）

聊天输入框与群聊面板共用的纯逻辑：未发送草稿的本机保存、群成员本轮运行状态汇总。

## 目录内容

| 文件 | 职责 |
|---|---|
| `chat-draft.ts` | 会话草稿（仅本机 `localStorage`）：按会话读写与清除、长度上限截断、异常静默降级 |
| `group-collaboration.ts` | 从最近一轮事件派生群成员运行状态、轮次序号与整体进度；成员索引、成员消息归并、摘要文案均拆为具名内部函数 |
| `group-collaboration.test.ts` | 分派/成员终态/未返回判定、轮次隔离与摘要文案断言 |
| `model-selection.ts` | 聊天模型选择的本地记忆：按 `session_id` 读写/清除；另存本机收藏模型列表，并广播目录/收藏变更事件 |
| `model-selection.test.ts` | 模型选择读写、清除与收藏广播断言 |

## 模块入口

- 草稿：`readChatDraft` / `writeChatDraft` / `clearChatDraft`（`CHAT_DRAFT_MAX_LENGTH` 为单会话上限）。
- 群协作：`buildGroupCollaboration(events, members)`。
- 模型选择：`readModelChoice` / `writeModelChoice` / `modelSelectionKey`（配合 `hooks/use-chat-model-selection`）。
- 收藏：`readFavoriteModelIds` / `writeFavoriteModelIds`（配合 `hooks/use-model-favorites`；聊天选择器「收藏」分组置顶）。

## 依赖边界

- 依赖 `@/lib/api/types`、`@/lib/api/bots`（群成员类型）与 `@/i18n`。
- 草稿不落库、不上传、不跨设备；不得在此模块发起请求。

## 验证方式

```bash
pnpm exec tsc --noEmit
```
