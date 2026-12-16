# Bot 入站协议面板（components/bots）

`/bots` 页「入站协议」标签页的展示与凭证管理组件。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `bot-inbound-panel.tsx` | 入站端点与凭证列表；`canWrite` 为 false 时隐藏凭证签发表单与撤销入口，仅保留只读查看与复制 |

## 依赖边界

- 读写权限由宿主页 `/bots` 按 `asset.bot.read` / `asset.bot.write` 判定后以 `canWrite` 传入。
- 数据经 `@/lib/api/bots`（`botApi`）、`@/lib/bots/bot-inbound`，不直接拼请求。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
```
