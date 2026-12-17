# 我的服务路由（app/services）

`/services` 普通用户自助接入 MCP / A2A 服务页入口。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `page.tsx` | 渲染 `MyServices`（仅管理当前用户自建服务；权限门控在组件内） |

## 依赖边界

- 仅依赖 `@/components/services/my-services`；管理员全局服务配置仍在 `/admin`。
- 页面访问受 `FrontendRouteGuard`（`asset.mcp.read` 或 `asset.a2a.read`）与组件内按标签三态门控保护；前端门控不替代后端接口鉴权。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/components/services
pnpm exec tsc --noEmit
pnpm lint:i18n
```
