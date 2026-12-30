# API 客户端（lib/api）

后端接口的类型化 HTTP 客户端与共享类型，按资源拆分模块；组件与纯逻辑层统一从本目录导入，不直接拼接请求 URL。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `fetch.ts` | 请求封装：基地址解析、Token 注入/刷新、`ApiError`、统一响应拆包、SSE 创建与解析（增量处理跨块 CRLF） |
| `index.ts` | 常用 API 实例的汇总导出 |
| `types.ts` | 共享类型（SSE 事件、会话、任务、模型、套餐积分等；含 `PlanScope` / `PlanCreditsSummary` / `CreditPricing` 等） |
| `auth.ts` | 登录/注册/SSO/第三方登录与绑定/账号注销与恢复/登录方式查询；`logout` 尽力通知后端注销令牌（显式传入已缓存令牌，不阻塞本地登出） |
| `session.ts` / `session-queue.ts` | 会话 CRUD、聊天 SSE、文件/Shell/VNC、排队状态查询与取消 |
| `file.ts` | 文件上传、元信息、直链解析与下载 |
| `drive.ts` | 资料库-文件库：目录/文件树、正文读写（乐观锁 `base_updated_at`）、上传/预签名下载、分享/外链、公开分享外链元信息与下载地址、收藏、Agent 写授权与配额管理 |
| `config.ts` | 应用配置（Agent 通用配置、登录方式、SMTP）读写 |
| `system-settings.ts` | 公开品牌/导航配置与系统设置覆盖项 |
| `features.ts` | 前端功能开关快照（`UiFeatures`，含 `organization_console` 等） |
| `models.ts` | 模型目录、个人模型与聊天模型选择；并集中导出模型协议默认地址（`MODEL_PROVIDER_PRESETS` / `MODEL_PROVIDERS`）与默认上下文/输出 token 常量 |
| `server-ui-config.ts` | 服务端 UI 配置读取 helper（仅布局/元数据服务端调用）：服务端绝对 API 地址解析、1.5s 超时请求与 10s 失败缓存，未配置时返回空对象 |
| `admin.ts` | 管理端接口（用户/组织/角色/权限/计划/用户订阅分配与取消/套餐积分额度与定价/内容治理/技能/MCP/A2A/资产/配额/版本发布/授权审计等） |
| `subscription.ts` | 用户端套餐积分接口：摘要、流水、每轮 token 用量、可升级计划、充值积分、升级套餐 |
| `organization.ts` | 组织控制台独立请求层：只访问 `/organization/**`，不 import `admin.ts`，类型在本文件独立定义 |
| `bots.ts` / `knowledge.ts` / `memory.ts` / `project.ts` | Bot 目录与入站、知识库、用户记忆、项目 |
| `skill-center.ts` | 技能中心：目录、版本、安装/收藏、上传、对话提炼 |
| `task.ts` / `task-ledger.ts` | 任务文件/Shell/排队与任务账本只读聚合 |
| `user-services.ts` / `user-settings.ts` | 用户级 MCP/A2A 服务配置与助理回复语气/人设 |
| `auth.test.ts` / `drive-public.test.ts` / `server-ui-config.test.ts` / `fetch.sse.test.ts` / `fetch.i18n.test.ts` | 认证与登出、公开分享外链、服务端配置读取降级/缓存、SSE 字节级分块解析与 i18n 请求头测试 |

`fetch.ts` 的 SSE 解析按字节处理跨块 CRLF，测试逐字节验证三种行尾、UTF-8 与末尾无空行的旧载荷。`organizationApi` 支持候选用户查询的可选 `exact` 参数（完整用户名或手机号精确匹配）。`userSettingsApi` 读写 `/user-settings/assistant-style`，用户身份由后端从令牌解析。

管理端列表接口（MCP/A2A、内容治理、资料库配额、桌面端发布历史、模型目录与用量）支持可选 `page`/`page_size` 参数，响应新增可选 `pagination`（`{total, page, page_size, total_pages}`），相关类型已同步扩展，缺省 `pagination` 时组件按当前列表长度降级。

## 依赖边界

- 仅依赖浏览器 `fetch` / `EventSource` 与 `@/i18n`（错误文案），不导入 React 或 `@/app`。
- 统一响应体 `{code, msg, data}` 由 `fetch.ts` 拆包，业务错误以 `ApiError.code` 分类，禁止按文案文本判断。
- 不在此层做权限判断；权限门控在组件 / Provider 层通过 `useAuth().can` 完成。

## 验证方式

```bash
# 在 ui/ 下
pnpm test src/lib/api
pnpm exec tsc --noEmit
```
