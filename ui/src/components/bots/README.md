# Bot 入站协议面板（components/bots）

`/bots` 页「入站协议」标签页的展示与凭证管理组件。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `bot-inbound-panel.tsx` | 入站端点与凭证列表的状态编排与请求；`canWrite` 为 false 时隐藏凭证签发表单与撤销入口，仅保留只读查看与复制 |
| `bot-inbound-sections.tsx` | 入站展示分区：对外地址、一次性明文提示、凭证列表状态分派与调用示例，及地址派生/时间格式化纯函数 |
| `bot-inbound-sections.test.tsx` | 地址派生、时间格式化、复制与吊销门控、凭证列表四态断言 |

## 依赖边界

- 读写权限由宿主页 `/bots` 按 `asset.bot.read` / `asset.bot.write` 判定后以 `canWrite` 传入。
- 数据经 `@/lib/api/bots`（`botApi`）、`@/lib/bots/bot-inbound`，不直接拼请求。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
```
