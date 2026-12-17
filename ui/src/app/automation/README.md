# 自动化任务路由（app/automation）

`/automation` 页入口，渲染自动化任务面板。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | 渲染 `TaskManagementPanel`（已配置定时任务 / 执行历史 / 任务模板 / 例程四视图，权限门控在组件内） |

## 依赖边界

- 仅依赖 `@/components/automation/task-management-panel`。
- 页面访问受布局层 `FrontendRouteGuard`（`asset.automation.read`）与面板内三态门控双重保护；前端门控不替代后端接口鉴权。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/components/automation
pnpm exec tsc --noEmit
pnpm lint:i18n
```
