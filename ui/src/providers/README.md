# React Providers（providers）

应用级 React 上下文 Provider，挂载于根布局。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `auth-provider.tsx` | 登录态、平台/组织有效权限码与 `can(code, orgId?)`（有选中组织时查组织权限码，否则查平台权限码） |
| `sessions-provider.tsx` | 会话列表数据与 SSE 订阅；按 `asset.task.read` 门控（无读码不请求列表/SSE），写操作按 `asset.task.write` 拦截 |
| `sessions-provider.test.tsx` | 门控断言：无读码不请求列表与 SSE、有读码拉取并建立 SSE |
| `projects-provider.tsx` | 项目上下文 |
| `app-settings-provider.tsx` | 应用设置（品牌、导航、功能配置） |
| `motion-provider.tsx` | 动效偏好与上下文（`data-motion` 同步与系统「减少动态效果」跟随） |
| `motion-provider.test.tsx` | 动效偏好默认值、系统偏好跟随与手动覆盖断言 |
| `theme-provider.tsx` | 主题上下文（明暗三态，next-themes 写入 `.dark`） |
| `theme-style-provider.tsx` | 主题风格上下文（`data-theme` 同步、本机持久化与跨标签页同步），与明暗模式正交 |
| `theme-style-provider.test.tsx` | 默认不写属性、选择后写入、非法值回落、子树零重渲染与 `.dark` 互不干扰断言 |

## 依赖边界

- 仅依赖 `@/lib/*`、`@/hooks/*`、`@/i18n/*`，不依赖 `@/app`。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
```
