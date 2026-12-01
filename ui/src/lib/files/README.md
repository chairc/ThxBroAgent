# 文件与附件（lib/files）

附件选择、预览类型判定与文件同步状态徽标的纯逻辑。

## 目录内容

| 文件 | 职责 |
|---|---|
| `file-collector.ts` | 拖拽/选择文件夹时递归收集文件条目（浏览器 `FileSystemEntry` 最小接口，便于单测 mock） |
| `file-preview.ts` | 按扩展名判定 `PreviewKind`，并给出各类型预览体积上限 |
| `sync-status.ts` | 文件同步状态徽标（`SYNCING` / `PENDING` / `LOST` / `FAILED`）与可下载判定 |

## 模块入口

- 收集：`collectFilesFromEntries`（`DEFAULT_MAX_FILES` 为默认上限）。
- 预览：`resolvePreviewKind` / `exceedsPreviewLimit` / `PREVIEW_LIMITS`。
- 同步：`getSyncBadge` / `isDownloadable`。

## 依赖边界

- 依赖浏览器标准 API、`lucide-react` 图标与 `@/i18n`；不直接请求后端，文件读写由 `@/lib/api/file` 负责。

## 验证方式

```bash
pnpm exec tsc --noEmit
```
