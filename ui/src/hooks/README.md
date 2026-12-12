# ui/src/hooks

`use-session-detail.ts` 通过 upsertSessionFile 保留已同步的同路径历史版本。

`use-execution-history.ts` 统一轮询、删除刷新及请求失效处理。`use-execution-history.test.ts` 验证逆序返回、错误和末页删除。

`use-execution-history.test.ts` 验证等待与原有筛选共存。

`use-execution-history.test.ts` 测试通过具名 Hook 分别挂载筛选和分页，按 React 规则检查调用位置。
