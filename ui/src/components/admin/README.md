# 管理端组件（admin）

`/admin` 系统管理面板的视图组件集合，由 `system-management-panel.tsx` 按 `?tab=` 懒加载并保活。

## 目录内容

| 文件 | 职责 |
|---|---|
| `system-management-panel.tsx` | 面板容器：视图切换、懒加载与保活、共享 MCP/A2A 数据 |
| `general-config.tsx` | 通用配置：平台品牌、侧边栏、登录方式（统一身份认证/手机号密码/邮箱，第三方独立为「其他登录方式」并内嵌平台管理）、注册方式分区（含第三方联系方式策略）、邮箱 SMTP 配置、Agent 配置；开关文案不绑定控件，仅点击开关切换；图片上传使用本地化按钮，避免浏览器原生「选择文件」文案 |
| `general-config.test.tsx` | 登录配置分区、第三方平台内嵌与“点击文案不切换开关”的行为断言 |
| `third-party-login.tsx` | 第三方登录平台配置（内嵌于登录配置「其他登录方式」）：CRUD、启停、排序、密钥只写不读、连通性测试 |
| `user-management.tsx` | 用户管理与超管手动创建用户（密码只写入后端哈希，不发送给用户）；超管可查看待注销账户并撤销注销 |
| `service-management.tsx` | MCP / A2A 服务管理 |
| `model-provider.tsx` | 模型供应商入口：`model_catalog` 开启时渲染数据库模型目录（官方/个人/用量），关闭时渲染旧四页签配置 |
| `model-catalog-admin.tsx` | 模型目录（官方模型增删改/配额/巡检/默认互斥 + 个人模型只读表与强制停用），右侧编辑抽屉分接入/能力/参数/配额四组 |
| `model-usage.tsx` | 用量报表：日期范围 + 分组维度（模型/用户/天）+ 柱状图 + 表格 + 前端本地 CSV 导出 |
| `model-provider-legacy.tsx` | 旧四页签 LLM 配置（主/规划/视觉/轻快档），仅在模型目录关闭时渲染，阶段二随旧配置一并删除 |
| `content-governance.tsx` / `content-review.tsx` | 内容治理与审核 |
| `skill-management.tsx` | 系统技能管理 |
| `tool-pack-management.tsx` | 工具包管理 |
| `bot-management.tsx` | Bot 管理 |
| `desktop-release-manager.tsx` | 桌面端版本管理 |
| `asset-overview.tsx` / `orphan-assets.tsx` | 资产总览与孤儿资产（超管） |
| `admin-section-layout.tsx` | 管理端子页面统一布局；左侧标签超长时悬停滚动，避免英文标签溢出按钮 |

## 依赖边界

- 数据全部经 `@/lib/api`（`adminApi` / `configApi` / `modelApi` / `systemSettingsApi`），不直接拼请求。
- 模型目录相关数据与操作走 `modelApi`（`/app-config/models*`），密钥只写不读；`model_catalog` 关闭时入口整体回落到旧页签。
- 用户可见文案全部来自 `@/i18n`，禁止硬编码中文或英文。
- 表单下拉统一使用 `@/components/ui/select`（圆角弹层、选中项圆角高亮），不再使用原生 `<select>`。
- 仅管理员/超管可见的视图由容器与接口双层校验，前端隐藏不作为权限边界。
- 刷新按钮统一走 `@/hooks/use-refresh` + `@/components/ui/refreshable-content`：动效开启时内容区展示毛玻璃遮罩与居中加载圈，动效关闭时直接刷新且不渲染任何刷新视觉反馈。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm lint:i18n
pnpm test
```
