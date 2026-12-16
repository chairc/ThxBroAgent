# 知识库（components/knowledge）

知识库列表、知识库设置与文档/分块管理界面，供 `/knowledge` 与 `/library` 知识库标签复用。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `knowledge-manager.tsx` | 知识库主面板：按 `asset.library.knowledge.read/write` 三态门控（无读码不请求列表/文档并提示无权限，无写码隐藏新建/设置/启停/删除/导入等写入口并展示只读提示） |
| `knowledge-create-wizard.tsx` | 新建知识库向导 |
| `knowledge-form-dialog.tsx` | 知识库设置表单 |
| `document-import-dialog.tsx` | 文档导入面板 |
| `document-detail-view.tsx` | 文档详情与分块/向量管理；`readOnly` 时隐藏分块与向量的写入口 |
| `chunk-form-dialog.tsx` / `chunk-vector-dialog.tsx` | 分块内容与检索向量编辑弹窗 |
| `knowledge-manager.test.tsx` | 门控断言：无读码不请求、只读隐藏新建入口、读写展示新建入口 |

## 依赖边界

- 数据经 `@/lib/api/knowledge`（`knowledgeApi`），组件内不直接拼请求。
- 依赖 `@/hooks/use-asset-permission`、`@/components/asset-permission-gate`、`@/i18n`、`components/ui/*`。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
pnpm lint:i18n
```
