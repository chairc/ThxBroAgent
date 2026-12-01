# Markdown 渲染（components/markdown）

统一的 Markdown 渲染入口，供聊天消息、错误卡片、思考过程、技能说明与文件预览共用。

## 目录内容

| 文件 | 职责 |
|---|---|
| `markdown-content.tsx` | `MarkdownContent`：`react-markdown` + `remark-gfm`，按 `muted` 变体切换字号与配色；内置 CJK 相邻 URL 的 autolink 边界修正与表格/代码块样式 |

## 模块入口

- 唯一导出：`MarkdownContent`（`content`、`className`、`muted`）。
- 新增渲染规则（如新的元素样式或插件）直接补在本组件，不另建第二套 Markdown 渲染。

## 依赖边界

- 依赖：`react-markdown` / `remark-gfm` / `@/lib/utils`（`cn`）。
- 不导入业务 Provider 或接口；渲染安全兜底：`href` 含 CJK 时降级为纯文本，外链统一 `target="_blank"` + `rel="noopener noreferrer"`。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm test src/components/chat
```
