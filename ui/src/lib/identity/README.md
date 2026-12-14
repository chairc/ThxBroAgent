# 身份域前端纯逻辑（lib/identity）

管理端用户/组织/角色/权限导入导出共用的纯函数，不含 React 与网络请求。

## 目录内容

| 文件 | 职责 |
|---|---|
| `csv.ts` | `serializeCsv()` / `parseCsv()` / `csvToRecords()` / `downloadCsv()` / `readFileAsText()`：RFC 4180 子集的序列化与解析、带 BOM 的浏览器下载 |
| `csv.test.ts` | 逗号/引号/换行转义、BOM 与空行剔除、表头组装记录 |

## 模块入口

- 按文件导入：`@/lib/identity/csv`；不建 barrel 出口。
- 导入导出组件（`csv-import-dialog.tsx`）与各管理分区直接调用，不在组件内重复实现转义逻辑。

## 依赖边界

- 只依赖浏览器标准 API（`Blob` / `URL` / `File.text`），不导入 `@/lib/api`、组件或 Provider。
- 不在本目录新增用户可见文案字面量。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/lib/identity
pnpm exec tsc --noEmit
pnpm lint:i18n
```
