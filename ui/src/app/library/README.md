# 资料库页（app/library）

`/library` 路由入口，仅渲染 `components/library` 的 `LibraryShell`。

## 目录内容

| 文件 | 职责 |
|---|---|
| `page.tsx` | 资料库页：单入口双标签（知识库 / 文件库）；侧边栏入口「资料库」由 `components/sessions/left-panel.tsx` 按 `library` 开关切换 |

## 依赖边界

- 仅依赖 `@/components/library/library-shell`；页面级逻辑（开关降级、标签切换）全部在组件内，不在此处复制。
- 标签显隐与面板挂载按 `asset.library.knowledge.read` / `asset.library.drive.read` 门控；均无读码时提示无权限。
- `/knowledge` 保持可用，开关关闭时导航与页面均与改造前一致（按 `asset.library.knowledge.read` 门控）。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm test
```
