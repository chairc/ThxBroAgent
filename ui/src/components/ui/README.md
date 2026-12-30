# 基础 UI 组件（components/ui）

全站复用的 shadcn / Radix 风格基础组件，统一使用 `cn()` 合并样式，颜色与间距走 CSS 变量并支持 `dark:`。业务组件从本目录按需导入，不要自造平行基础组件。

## 目录内容

| 文件 | 导出 / 职责 |
| --- | --- |
| `button.tsx` / `input.tsx` / `textarea.tsx` / `label.tsx` / `badge.tsx` / `avatar.tsx` | 基础表单与展示控件（`Button` / `Input` / `Textarea` / `Label` / `Badge` / `Avatar`） |
| `dialog.tsx` / `sheet.tsx` / `confirm-dialog.tsx` | 模态对话框、侧边抽屉与通用确认弹窗（`ConfirmDialog`，支持可选 `loadingText` 保留各域 loading 文案） |
| `dropdown-menu.tsx` / `select.tsx` / `segmented-control.tsx` | 下拉菜单、圆角 Select 弹层与分段控件（`SegmentedControl`） |
| `switch.tsx` / `field.tsx` / `item.tsx` / `separator.tsx` / `scroll-area.tsx` / `skeleton.tsx` | 开关、字段容器、列表项、分隔线、滚动区域与骨架屏 |
| `sidebar.tsx` | 应用侧栏基座与 `SidebarTrigger` / `HEADER_SIDEBAR_TRIGGER_CLASS` |
| `page-header.tsx` | 页面标题栏（标题、描述与操作区） |
| `data-pagination.tsx` | 通用后台分页导航（`DataPagination`）：总条数、每页条数切换、上一页/下一页与页码跳转，跳转输入草稿绑定当前页码（页码变化即重置为当前页），支持禁用与自定义 `aria-label` |
| `refreshable-content.tsx` / `refresh-icon.tsx` | 刷新反馈容器（动效开启时毛玻璃遮罩 + 加载圈）与旋转图标 |
| `hover-scroll-text.tsx` | 超长文本悬停滚动展示 |
| `kbd.tsx` / `sonner.tsx` / `tooltip.tsx` | 快捷键键帽、全局 Toast 容器与 Tooltip |
| `storage-size-input.tsx` | 存储容量输入（数字 + 单位下拉 `B/KB/MB/GB/TB`，1024 进制，对外始终以字节整数回调） |
| `refreshable-content.test.tsx` / `select.test.tsx` / `badge.test.tsx` / `storage-size-input.test.tsx` | 刷新反馈、Select、Badge 变体与存储单位换算断言 |

## 主题 token 约定

- 颜色一律走语义 token，禁止写 Tailwind 调色板类、十六进制或 rgb（`pnpm lint:theme` 门禁扫描）。
- 状态色优先用**角色 token**：`--success` / `--success-foreground` / `--success-surface` / `--success-border`（`warning` / `info` / `destructive` 同构）。软徽标写法：`bg-success-surface text-success-foreground border-success-border`，`Badge` 已内置 `success` / `warning` / `info` 三个变体。
- 既有代码迁移用**语义色阶**：`--success-50` … `--neutral-900`（与 Tailwind 调色板逐值等价，供 1:1 替换，不改变默认主题观感）；新代码不要新增色阶档位。
- 标题字体用 `font-heading`（默认等同正文，仅 `ink` 主题为衬线栈）。

## 依赖边界

- 仅依赖 Radix UI、`lucide-react`、Tailwind 工具类、`cn()` 与 `@/i18n`（必要文案）。
- 不导入业务域组件或 `@/providers`（`sonner` 仅渲染 Toast 容器）。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/components/ui
pnpm exec tsc --noEmit
pnpm lint:i18n
```
