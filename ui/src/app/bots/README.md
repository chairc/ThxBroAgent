# Bot 群聊页（app/bots）

`/bots` 路由入口：选择可用 Bot 创建群聊会话，或切换到入站协议标签页（受 `discovery_guide` 开关控制）。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | Bot 群聊页；按 `asset.bot.read` / `asset.bot.write` 三态门控：无读码不请求 Bot 列表并提示无权限，无写码禁用选择、隐藏创建群聊入口并传入只读态给 `BotInboundPanel` |
| `page.test.tsx` | 门控断言：无读码不请求、只读隐藏创建入口、读写展示创建入口 |

## 依赖边界

- 依赖 `@/lib/api/bots`、`@/components/bots/bot-inbound-panel`、`@/hooks/use-asset-permission`、`@/components/asset-permission-gate`。
- 创建群聊后跳转 `/sessions/{id}`。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
```
