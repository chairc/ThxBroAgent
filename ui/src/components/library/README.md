# 资料库（components/library）

资料库与文件库的用户端界面：`/library` 双标签外壳（知识库 + 文件库）与文件库的全部交互。

## 目录内容

| 文件 | 职责 |
|---|---|
| `library-shell.tsx` | 资料库外壳：单入口双标签，知识库标签复用 `KnowledgeManager`；`library` 开关关闭时退化为原知识库页面；按 `asset.library.knowledge.read` / `asset.library.drive.read` 显隐标签与挂载面板，均无读码提示无权限 |
| `library-shell.test.tsx` | 开关开/关与读码门控断言：关闭态无标签、开启态双标签与外链能力透传、仅知识库/仅文件库读码与全无读码场景 |
| `drive-manager.tsx` | 文件库主面板：状态/请求编排（筛选、文件夹树、文件列表、上传、新建、删除、收藏、加入对话、Agent 授权与配额条），详情区委派给 `drive-detail-panel.tsx`；按 `asset.library.drive.read/write` 三态门控（无读码不请求并提示，只读隐藏上传/新建/编辑/删除/共享/收藏/Agent 入口并提示） |
| `drive-detail-panel.tsx` | 文件库详情面板：宽屏可拖拽分栏 / 窄屏全屏覆盖层，按写权限与类型在编辑器与预览间切换 |
| `drive-detail-panel.test.tsx` | 详情面板宽窄屏布局、编辑器/预览切换、权限与收藏状态转发断言 |
| `drive-manager.test.tsx` | 列表与配额渲染、新建文件夹、删除二次确认、加入对话缓存与事件广播；无读码零请求与只读隐藏写入口断言 |
| `drive-tree.tsx` | 文件夹树：根目录固定，子目录按需懒加载；`currentPathIds` 变化时只展开当前路径的祖先链并高亮（其他进入过的分支自动合上）；点击节点回传完整祖先链 |
| `drive-tree.test.tsx` | 文件夹树断言：深层路径展开祖先链并高亮、节点点击回传完整祖先链、切换目录自动合上旧分支、未进入时不展开 |
| `drive-editor.tsx` | 文本编辑器（CodeMirror）：Markdown/HTML/TXT，Markdown 复用 `MarkdownContent` 预览，HTML 使用 sandbox iframe，保存带 `base_updated_at` 乐观锁 |
| `drive-editor.test.tsx` | 保存按钮启用条件、保存载荷与 409 冲突提示 |
| `drive-preview.tsx` | 预览外壳与操作栏：下载、共享、加入对话、Agent 与收藏；`canWrite=false` 时隐藏收藏/共享/编辑/Agent 入口，内容区委派给 `drive-preview-content.tsx` |
| `drive-preview-content.tsx` | 预览内容渲染与类型判定纯函数 `resolveDrivePreviewKind`（图片/PDF/文本/Office 抽取文本/二进制下载） |
| `drive-preview-content.test.tsx` | 类型判定与各预览分支渲染断言 |
| `drive-share-dialog.tsx` | 站内共享（viewer/editor）与外链创建/复制/撤销，外链受 `library_share_link` 开关控制 |
| `drive-quota-bar.tsx` | 云空间用量条：不限/接近/超限三态与颜色提示 |
| `drive-quota-bar.test.tsx` | 三态渲染与进度宽度断言 |
| `public-share-view.tsx` | 外链公开查看页：令牌即凭证，仅展示名称/大小/下载，支持访问密码；请求与下载地址统一走 `driveApi` 公开外链方法 |

## 模块入口

- 页面级入口：`LibraryShell`（`/library` 使用）。
- 外链入口：`PublicShareView`（`/drive/public/[token]` 使用）。
- 「加入对话」通过 `sessionStorage` 的 `drive_pending_attachments` 与 `drive:attach` 事件对接 `components/chat/chat-input.tsx`。

## 依赖边界

- 依赖：`@/lib/api/drive`、`@/lib/api/session`、`@/lib/api/system-settings`、`components/ui/*`、`components/preview/resizable-panel`、`components/markdown/markdown-content`、`@/i18n`、`@/hooks/use-ui-features`、`@/hooks/use-mobile`、`@/hooks/use-asset-permission`、`@/components/asset-permission-gate`、`@/providers/motion-provider`。
- 公开外链页 `public-share-view.tsx`（`/drive/public/[token]`）不挂权限码；无读码门控仅作用于登录态文件库。
- 不导入 `@/app`；文件库所有读写经 `driveApi`，不直接拼请求。
- 用户可见文案全部来自 `@/i18n` 的 `library.*`，禁止硬编码中文或英文。

## 动效与交互

- 动效统一走 `useMotion()` 开关：开启时才追加 `motion-list-item`（列表逐项入场，按序设置 `--motion-index`）与 `motion-fade-up`（标签页切换、预览/编辑面板、空态）；关闭时零动画，与全局 `[data-motion="off"]` 兜底一致。
- 所有可点击元素（标签页、筛选、面包屑、树节点、文件行）显式带 `cursor-pointer`，悬停统一用 `transition-colors` 反馈。

## 响应式布局

- `md` 及以上显示左侧文件夹树（`w-44`）；更窄屏幕隐藏树，用筛选与面包屑在列表内导航。
- 预览/编辑器：`>= 1280px` 为右侧可拖拽分栏，复用 `components/preview/resizable-panel`（左缘手柄拖拽、宽度写入 `localStorage` 的 `drive-detail-panel-width`，默认 520px）；更窄屏幕点击文件弹出全屏覆盖层，顶部「返回」回到列表，编辑器的关闭按钮在窄屏直接回列表、宽屏回预览。
- 两种形态按视口只渲染一种（`useIsWideScreen`），避免编辑器/预览重复挂载。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
pnpm lint:i18n
```
