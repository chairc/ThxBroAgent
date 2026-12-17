# 业务组件（components）

前台与管理端的业务组件根目录，按业务域分子目录。

## 目录内容

| 文件 / 目录 | 职责 |
| --- | --- |
| `asset-permission-gate.tsx` | 前台 asset 权限通用门控：`AssetPermissionGate`（无读码不挂载子节点并提示无权限）、`AssetNoPermission`、`AssetReadonlyHint`（只读提示条） |
| `asset-permission-gate.test.tsx` | 门控断言：有读码渲染子节点、无读码不挂载并提示、只读提示文案 |
| `frontend-route-guard.tsx` | 前台路由访问门控：布局层按 `usePathname` + `canAccessFrontendRoute` 校验 asset 读码，缺码不挂载页面子节点并提示无权限 |
| `frontend-route-guard.test.tsx` | 路由门控断言：缺码拒绝、有码放行、`/library` 任一读码、管理台交由 AuthGuard |
| `admin/` | 平台管理端组件 |
| `automation/` | 自动化任务组件 |
| `bots/` | Bot 入站协议面板 |
| `chat/` | 会话对话、工具卡片与详情组件 |
| `knowledge/` | 知识库管理面板 |
| `library/` | 资料库与文件库组件 |
| `markdown/` | 统一 Markdown 渲染组件 |
| `memory/` | 用户记忆管理组件（设置窗口「我的记忆」复用） |
| `organization/` | 组织控制台组件 |
| `preview/` | 文件与工具结果预览面板 |
| `projects/` | 项目列表与项目表单弹窗 |
| `services/` | 我的服务（MCP / A2A）组件 |
| `sessions/` | 会话列表与左侧导航面板 |
| `settings/` | 设置弹窗面板 |
| `skills/` | 技能中心组件 |
| `tasks/` | 任务总览组件 |
| `toggles/` | 主题 / 语言 / 动效偏好切换控件 |
| `vnc/` | 远程桌面（noVNC）组件 |
| `ui/` | shadcn/Radix 基础组件 |

## 依赖边界

- 前台 asset 权限门控统一经 `@/hooks/use-asset-permission`（内部调用 `useAuth().can`），仅做 UI 显隐与请求抑制，不构成接口安全边界。
- 用户可见文案全部来自 `@/i18n`，禁止硬编码中文或英文。

## 验证方式

```bash
# 在 ui/ 下
pnpm test
pnpm exec tsc --noEmit
pnpm lint:i18n
```
