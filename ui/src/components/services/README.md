# 我的服务（components/services）

普通用户自助接入 MCP / A2A 服务的前台页面组件（`/services`）。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `my-services.tsx` | 我的服务页：按 `asset.mcp.read/write` 与 `asset.a2a.read/write` 分标签三态门控——无读码的标签隐藏且不请求该资源列表，均无读码提示无权限；无写码隐藏新增/启停/编辑/删除并提示只读 |
| `my-services.test.tsx` | 门控断言：无读码零请求、仅 MCP 读码只加载 MCP 并只读、读写码齐备展示新增入口 |

## 依赖边界

- 数据经 `@/lib/api` 的 `userServiceApi`（`/user-services/**`），不直接拼请求。
- 依赖 `@/hooks/use-asset-permission`、`@/components/asset-permission-gate`、`@/i18n`、`components/ui/*`。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
pnpm lint:i18n
```
