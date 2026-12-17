# 用户记忆组件（components/memory）

用户长期记忆的增删与项目筛选界面，供设置窗口「我的记忆」面板（`settings/panel-memory.tsx`）复用；`/memory` 独立页面已下线。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `memory-manager.tsx` | 记忆管理：分类展示、增删、项目筛选与空态；记忆类别标签映射按展示顺序定义 |

## 依赖边界

- 数据经 `@/lib/api/memory`（`memoryApi`），不直接拼请求；面板外壳与标题由 `settings/panel-shell.tsx` 提供。
- 用户可见文案来自 `@/i18n`（`memory.*`）。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
pnpm lint:i18n
```
