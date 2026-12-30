# 工具调用渲染（components/chat/tool-use）

会话时间线中工具调用卡片的按类型分发与展示，统一由 `index.tsx` 根据工具名选择具体卡片。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `index.tsx` | 工具卡片分发入口：按工具名映射到对应工具卡片，未知工具回退 `default-tool.tsx` |
| `default-tool.tsx` | 通用工具调用卡片（参数、状态与结果展示） |
| `bash-tool.tsx` | Shell 命令执行卡片（命令、输出与退出状态） |
| `file-tool.tsx` | 文件读写/检索类工具卡片 |
| `browser-tool.tsx` | 浏览器自动化工具卡片 |
| `search-tool.tsx` | Web 搜索工具卡片 |
| `deep-research-tool.tsx` / `deep-research-utils.ts` | 深度研究工具卡片与纯函数工具 |
| `knowledge-tool.tsx` | 知识库检索工具卡片 |
| `mcp-tool.tsx` | MCP 外部工具调用卡片 |
| `a2a-tool.tsx` | A2A 远端 Agent 调用卡片 |
| `message-tool.tsx` | 向用户提问/通知工具卡片 |
| `tool-badge.tsx` / `utils.ts` | 工具状态徽标与工具名/状态展示辅助（工具类型与友好标签由带类型映射表/分派表驱动，未知工具统一降级） |
| `utils.test.ts` | 工具类型判定、友好标签映射、别名与未知工具降级断言 |

## 依赖边界

- 纯展示组件，数据由 `chat-message.tsx` / `process-group.tsx` 传入；不直接发起请求。
- 用户可见文案来自 `@/i18n`，工具名展示辅助由 `@/lib/session` 复用。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
pnpm lint:i18n
```
