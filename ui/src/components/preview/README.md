# 文件与工具预览（components/preview）

会话右侧预览面板：文档/PDF 预览、工具结果预览与可拖拽调整宽度的容器。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `file-preview-panel.tsx` | 文件预览面板：按文件类型选择渲染器，docx / xlsx / pptx 渲染库懒加载（重依赖不进首屏 bundle） |
| `pdf-preview.tsx` | PDF 画布预览：分页懒渲染与页数上限提示，超出提示下载查看完整内容 |
| `tool-preview-panel.tsx` | 工具调用结果预览面板 |
| `resizable-panel.tsx` | 可拖拽调整宽度的面板容器：拖拽停顿后同步宽度到状态并持久化，保留聊天主区最小宽度 |

## 依赖边界

- 仅依赖预览渲染库（`docx-preview` / `pptx-preview` / `pdfjs-dist` / `xlsx`）、`components/ui/*` 与 `@/i18n`。
- 不做数据请求，文件数据由会话详情/工具卡片传入。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm test
```
