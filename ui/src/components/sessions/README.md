# 会话与左侧面板（sessions）

会话列表、会话级操作弹窗与左侧主导航面板。

`left-panel.tsx` 有两种形态：

- 前台：基础功能条（新建任务 / 自动化任务 / 知识库 / 技能 / 插件 / 更多）、项目、任务列表、左下角用户菜单；
- 管理台：进入 `/admin` 后替换为系统管理树形导航（`@/components/admin/admin-nav-tree`），
  左下角提供「返回前台」按钮并保留用户菜单；前台快捷键在管理态不响应。
- 组织管理员/所有者：`/organization` 使用独立全屏管理布局，不渲染本左侧面板；用户菜单的
  「系统管理」入口按其身份指向 `/admin` 或 `/organization`。

## 目录内容

| 文件 | 职责 |
|---|---|
| `left-panel.tsx` | 左侧主导航面板：按路由切换前台 / 管理台形态并播放入场过渡（复用 `@/lib/ui/motion-transition` 的 `playPanelEnter`），管理态提供返回前台入口 |
| `left-panel.test.tsx` | 管理态断言：树形导航渲染、返回前台跳转、前台结构不渲染；前台路由保持原功能条与任务区 |
| `session-list.tsx` | 任务列表：按 `automation_task_id` 合并定时任务、分批渲染、触底加载与滚动容器适配 |
| `session-item.tsx` | 单个任务条目：标题、描述、时间、未读与操作菜单，支持定时任务合并展示 |
| `session-header.tsx` | 会话页顶部栏：标题、侧边栏开关与会话级操作入口 |
| `delete-session-dialog.tsx` | 删除任务确认弹窗：单条删除与定时任务批量删除 |
| `fork-session-dialog.tsx` | 分叉任务弹窗：从最后一轮用户消息之前复制历史并可选续跑 |
| `rename-session-dialog.tsx` | 重命名任务弹窗：受控输入，标题长度上限 `MAX_SESSION_TITLE_LENGTH` |

## 依赖边界

- 数据经 `@/hooks/use-sessions`、`@/providers/projects-provider`、`@/lib/api`，组件内不直接拼请求。
- 管理台导航复用 `@/components/admin/admin-navigation` 的可见性与 `?tab=` 解析，不复制分组表。
- 用户可见文案全部来自 `@/i18n`，禁止硬编码中文或英文。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm lint:i18n
pnpm test
```
