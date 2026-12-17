# 知识库路由（app/knowledge）

`/knowledge` 知识库管理页入口。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | 渲染 `KnowledgeManager`（左侧知识库列表、右侧文档导入/分块/检索预览；权限门控在组件内） |

## 依赖边界

- 仅依赖 `@/components/knowledge/knowledge-manager`。
- 页面访问受 `FrontendRouteGuard`（`asset.library.knowledge.read`）与组件内三态门控保护；资料库开启时 `/library` 提供统一双标签入口，`/knowledge` 保持兼容。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/components/knowledge
pnpm exec tsc --noEmit
pnpm lint:i18n
```
