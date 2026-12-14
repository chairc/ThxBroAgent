# 跨域基础工具（lib/utils）

不依赖 React 渲染的通用工具函数：类名合并、相对时间与文件大小格式化、顺序批量执行。

## 目录内容

| 文件 | 职责 |
|---|---|
| `index.ts` | `cn()`（clsx + tailwind-merge）、`withMinDuration()`、`formatRelativeDate()`、`formatFileSize()` |
| `batch.ts` | `runSequential()`：逐个提交批量动作，汇总成功与失败明细（单行失败不中断） |
| `batch.test.ts` | 顺序执行、失败汇总与空列表 |
| `utils.test.ts` | `formatRelativeDate` 的中英文标签与早于本周的 `MM/DD` 回退 |

## 模块入口

- 统一从 `@/lib/utils` 导入（解析到本目录 `index.ts`），`components.json` 的 `aliases.utils` 亦指向该路径。
- 新增工具函数直接补在 `index.ts`，不另建 barrel 文件，避免出现第二套导出入口；`batch.ts` 为需要独立导入的批量执行器。

## 依赖边界

- 允许依赖：`@/i18n`（`translate` / `resolveClientLocale` / `MessageKey`）、`clsx`、`tailwind-merge`。
- 不得导入组件、Provider 或 `@/lib/api`，保持工具层无业务耦合。
- 用户可见文案统一走 `@/i18n` 字典键，不在本目录新增中文字面量。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/lib/utils
pnpm exec tsc --noEmit
pnpm lint:i18n
```
