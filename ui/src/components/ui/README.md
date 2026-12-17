# 基础 UI 组件（components/ui）

全站复用的 shadcn / Radix 风格基础组件，统一使用 `cn()` 合并样式，颜色与间距走 CSS 变量并支持 `dark:`。业务组件从本目录按需导入，不要自造平行基础组件。

## 目录内容

| 文件 | 导出 / 职责 |
| --- | --- |
| `button.tsx` / `input.tsx` / `textarea.tsx` / `label.tsx` / `badge.tsx` / `avatar.tsx` | 基础表单与展示控件（`Button` / `Input` / `Textarea` / `Label` / `Badge` / `Avatar`） |
| `dialog.tsx` / `sheet.tsx` / `confirm-dialog.tsx` | 模态对话框、侧边抽屉与通用确认弹窗（`ConfirmDialog`） |
| `dropdown-menu.tsx` / `select.tsx` / `segmented-control.tsx` | 下拉菜单、圆角 Select 弹层与分段控件（`SegmentedControl`） |
| `switch.tsx` / `field.tsx` / `item.tsx` / `separator.tsx` / `scroll-area.tsx` / `skeleton.tsx` | 开关、字段容器、列表项、分隔线、滚动区域与骨架屏 |
| `sidebar.tsx` | 应用侧栏基座与 `SidebarTrigger` / `HEADER_SIDEBAR_TRIGGER_CLASS` |
| `page-header.tsx` | 页面标题栏（标题、描述与操作区） |
| `refreshable-content.tsx` / `refresh-icon.tsx` | 刷新反馈容器（动效开启时毛玻璃遮罩 + 加载圈）与旋转图标 |
| `hover-scroll-text.tsx` | 超长文本悬停滚动展示 |
| `kbd.tsx` / `sonner.tsx` / `tooltip.tsx` | 快捷键键帽、全局 Toast 容器与 Tooltip |
| `refreshable-content.test.tsx` / `select.test.tsx` | 刷新反馈与 Select 组件断言 |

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
