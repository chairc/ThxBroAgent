# 项目管理组件（components/projects）

左侧面板的项目列表与项目表单弹窗，数据由 `ProjectsProvider` 提供。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `project-list.tsx` | 项目列表：单个项目条目支持选中/取消与悬停操作菜单（编辑/删除等） |
| `project-form-dialog.tsx` | 项目创建/编辑弹窗 |

## 依赖边界

- 数据经 `@/providers/projects-provider` 与 `@/lib/api/project`，组件内不直接拼请求。
- 用户可见文案来自 `@/i18n`（`projects.*`）。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
pnpm lint:i18n
```
