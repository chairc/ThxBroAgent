# 管理端组件（admin）

`/admin` 系统管理面板的视图组件集合，由 `system-management-panel.tsx` 按 `?tab=` 懒加载并保活。

## 目录内容

| 文件 | 职责 |
|---|---|
| `system-management-panel.tsx` | 面板容器：视图切换、懒加载与保活、共享 MCP/A2A 数据 |
| `general-config.tsx` | 通用配置：平台品牌、侧边栏、登录/注册方式、邮箱 SMTP 配置、Agent 配置 |
| `third-party-login.tsx` | 第三方登录平台配置：CRUD、启停、排序、密钥只写不读、连通性测试 |
| `user-management.tsx` | 用户管理与超管手动创建用户（密码只写入后端哈希，不发送给用户） |
| `service-management.tsx` | MCP / A2A 服务管理 |
| `model-provider.tsx` | 模型供应商配置 |
| `content-governance.tsx` / `content-review.tsx` | 内容治理与审核 |
| `skill-management.tsx` | 系统技能管理 |
| `tool-pack-management.tsx` | 工具包管理 |
| `bot-management.tsx` | Bot 管理 |
| `desktop-release-manager.tsx` | 桌面端版本管理 |
| `asset-overview.tsx` / `orphan-assets.tsx` | 资产总览与孤儿资产（超管） |
| `admin-section-layout.tsx` | 管理端子页面统一布局 |

## 依赖边界

- 数据全部经 `@/lib/api`（`adminApi` / `configApi` / `systemSettingsApi`），不直接拼请求。
- 用户可见文案全部来自 `@/i18n`，禁止硬编码中文或英文。
- 仅管理员/超管可见的视图由容器与接口双层校验，前端隐藏不作为权限边界。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm lint:i18n
pnpm test
```
