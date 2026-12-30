# 会话与左侧面板（sessions）

会话列表、会话级操作弹窗与左侧主导航面板。

`left-panel.tsx` 有两种形态：

- 前台：基础功能入口（新建任务 / 任务总览 / 自动化 / 知识库或资料库 / 技能 / Bot 群聊 / 插件；`DISCOVERY_GUIDE_ENABLED` 开启时按「工作区 / 协作」分组并追加我的服务）、项目、任务列表、左下角用户菜单；入口按 `asset.*` 读码与 `asset.task.write` 过滤；
- 管理台：进入 `/admin`（平台管理员）或 `/organization`（组织 owner/admin）后替换为系统管理树形导航
  （`@/components/admin/admin-nav-tree`），左下角提供「返回前台」按钮并保留用户菜单；前台快捷键在管理态不响应。
  头像菜单「系统管理」按身份跳转对应管理路由。

## 目录内容

| 文件 | 职责 |
|---|---|
| `left-panel.tsx` | 左侧主导航面板外壳：按路由切换前台 / 管理台形态并播放入场过渡（复用 `@/lib/ui/motion-transition` 的 `playPanelEnter`），管理态提供返回前台入口，持有用户菜单与设置弹窗 |
| `left-panel-header.tsx` | 左侧面板顶部品牌区（Banner / 图标模式、深浅 LOGO）与管理台路由入口，主题切换与悬停浮层锁定 |
| `foreground-panel-content.tsx` | 前台侧栏内容区：入口权限/开关/路由分组纯函数、全局导航快捷键、功能条、任务区与一键新建会话 |
| `left-panel.test.tsx` | 管理态断言：树形导航渲染、返回前台跳转、前台结构不渲染；前台路由保持原功能条与任务区及一键新建会话回归 |
| `left-panel-header.test.tsx` | 品牌图标/深色 LOGO、Banner 回退、管理台链接与主题浮层锁定断言 |
| `foreground-panel-content.test.tsx` | 前台入口可见性与分组纯函数断言 |
| `session-list.tsx` | 任务列表：按 `automation_task_id` 合并定时任务、分批渲染、触底加载与滚动容器适配 |
| `session-item.tsx` | 单个任务条目：标题、描述、时间、未读与操作区组合，支持定时任务合并展示 |
| `session-item-actions.tsx` | 条目右侧操作区：相对时间与省略号菜单（移入/移出项目、重命名、删除），菜单展开期间淡出时间并阻止冒泡 |
| `session-item-actions.test.tsx` | 菜单项展示条件、归属禁用、冒泡阻止与展开态样式断言 |
| `session-header.tsx` | 会话页顶部栏：标题、侧边栏开关与会话级操作入口 |
| `delete-session-dialog.tsx` | 删除任务确认弹窗：单条删除与定时任务批量删除 |
| `fork-session-dialog.tsx` | 分叉任务弹窗：从最后一轮用户消息之前复制历史并可选续跑 |
| `rename-session-dialog.tsx` | 重命名任务弹窗：受控输入，标题长度上限 `MAX_SESSION_TITLE_LENGTH` |

## 依赖边界

- 数据经 `@/hooks/use-sessions`、`@/providers/projects-provider`、`@/lib/api`，组件内不直接拼请求。
- 管理台导航复用 `@/components/admin/admin-navigation` 的可见性与 `?tab=` 解析，不复制分组表。
- 前台入口按 asset 读/写码过滤：新建任务需 `asset.task.write`，任务列表/任务区需 `asset.task.read`，任务总览/自动化/资料库/技能/Bot/我的服务入口分别按对应读码显隐；无读码时任务区不渲染 `SessionList`。
- 用户可见文案全部来自 `@/i18n`，禁止硬编码中文或英文。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm lint:i18n
pnpm test
```
