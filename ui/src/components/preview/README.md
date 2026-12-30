# 文件与工具预览（components/preview）

会话右侧预览面板：文档/PDF 预览、工具结果预览与可拖拽调整宽度的容器。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `file-preview-panel.tsx` | 文件预览面板：状态/请求编排与加载态展示，内容渲染与加载器分别委派给下方模块 |
| `file-preview-content.tsx` | 预览内容渲染：按类型分发图片/PDF/HTML/docx/xlsx/pptx/文本/markdown 与不支持提示，含 `shouldShowSheetTabs` 纯函数 |
| `file-preview-loaders.ts` | 各类型预览数据加载器（图片/PDF/HTML/文本/xlsx 与结果应用） |
| `pdf-preview.tsx` | PDF 画布预览：分页懒渲染与页数上限提示，超出提示下载查看完整内容 |
| `tool-preview-panel.tsx` | 工具调用结果预览面板 |
| `resizable-panel.tsx` | 可拖拽调整宽度的面板容器：拖拽停顿后同步宽度到状态并持久化，保留聊天主区最小宽度 |
| `file-preview-content.test.tsx` / `file-preview-loaders.test.ts` | 预览内容分发与加载器纯逻辑断言 |

## 依赖边界

- 仅依赖预览渲染库（`docx-preview` / `pptx-preview` / `pdfjs-dist` / `xlsx`）、`components/ui/*` 与 `@/i18n`。
- 不做数据请求，文件数据由会话详情/工具卡片传入。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm test
```
