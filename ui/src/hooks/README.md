# 会话和执行历史 Hooks

- `use-session-detail.ts` 通过 `upsertSessionFile` 按编号更新附件。缺失编号时保留临时路径匹配，同路径的已同步版本彼此独立。
- `use-execution-history.ts` 统一两个历史视图的筛选、轮询、删除刷新和请求失效处理。`use-execution-history.test.ts` 验证逆序返回、过期错误、末页删除和等待状态筛选。
- `use-asset-permission.ts`：前台 asset 类读/写权限码判定（`useAssetPermission(readCode, writeCode?)`），沿用 `useAuth().can` 的平台/当前组织作用域语义，仅用于 UI 门控。

在 ui 目录执行 `pnpm test` 和 `pnpm exec tsc --noEmit`。
