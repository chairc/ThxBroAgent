# 偏好切换控件（components/toggles）

主题、语言、动效三个界面偏好的切换控件，供登录页右上角、左侧面板「外观设置」与设置窗口「功能 / 外观」面板复用。

## 目录内容

| 文件 | 职责 |
|---|---|
| `theme-toggle.tsx` | `ThemeToggle`（右上角主题按钮：明暗三态 + 主题风格 + 动效开关）+ `ThemeModeMenuItems`（三态 radio 列表）+ `ThemeStyleMenuItems`（主题风格 radio 列表）；明暗切换走 `useThemeTransition`，风格切换走 `useThemeStyleTransition` |
| `locale-toggle.tsx` | `LocaleToggle`（语言按钮）+ `LocaleMenuItems`（语言 radio 列表） |
| `motion-toggle.tsx` | `MotionToggle`（动效单行开关，读 `useMotion`） |
| `locale-toggle.test.tsx` | `LocaleToggle` 的 i18n 开关断言 |
| `motion-toggle.test.tsx` | `MotionToggle` 的开关与本地存储断言 |
| `theme-toggle.test.tsx` | 主题风格菜单项渲染、选中态与 `data-theme` 写入断言（菜单组件用最小替身） |

## 模块入口

- 三个组件各自命名导出；`*MenuItems` 变体供已有下拉菜单内嵌，避免重复维护选项顺序与选中态解析。
- 偏好存储：主题由 `next-themes`（Cookie）、语言由 `NEXT_LOCALE` Cookie、动效由 `localStorage`，均经各自 Provider 读写。

## 依赖边界

- 依赖：`components/ui/*`、`@/i18n`、`@/hooks`（`use-hydrated` / `use-theme-transition` / `use-theme-style`）、`@/providers`（`motion-provider` / `theme-style-provider`）、`@/lib/ui`。
- 本目录内 `theme-toggle.tsx` 复用同目录 `motion-toggle`；不得反向依赖 `components/sessions` 或 `components/settings`。
- 用户可见文案全部走 `@/i18n`（`nav.theme.*` / `nav.theme.style.*` / `nav.motion.toggle` / `common.switchLanguage`）。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/components/toggles
pnpm exec tsc --noEmit
pnpm lint:i18n
```
