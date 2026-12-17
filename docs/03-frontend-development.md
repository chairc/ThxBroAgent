# 前端开发指南 — 前端工程师

> **文档角色**: 专业前端开发工程师
> **适用读者**: 前端开发工程师
> **版本**: 2.1.0 | **更新日期**: 2026-12-17

---

## 一、技术栈

| 类别 | 技术 | 版本 |
|---|---|---|
| **框架** | Next.js（App Router） | 16.1.6 |
| **UI 库** | React | 19.2.3 |
| **语言** | TypeScript | 5.x |
| **样式** | Tailwind CSS | 4 |
| **组件库** | Radix UI + shadcn/ui 风格 | — |
| **图标** | Lucide React | 0.563.0 |
| **主题** | next-themes | 0.4.6 |
| **Markdown** | react-markdown + remark-gfm | — |
| **文件预览** | docx-preview / pptx-preview / pdfjs-dist / xlsx | — |
| **VNC** | @novnc/novnc | 1.5.0 |
| **通知** | sonner | 2.0.7 |
| **包管理** | pnpm | 9+（lockfile v9） |
| **测试** | Vitest + Testing Library | 4.1.9 |
| **Lint** | ESLint | 9 |

生产构建使用 `output: "standalone"`，以非 root 用户监听 3000。

---

## 二、项目结构

```
ui/
├── src/
│   ├── app/                       # App Router 页面
│   │   ├── layout.tsx             # 根布局（服务端注入 API 地址/品牌/语言）
│   │   ├── layout-client.tsx      # Provider 装配与 AuthGuard 路由守卫
│   │   ├── page.tsx               # 会话主页（对话 + 侧栏）
│   │   ├── login/page.tsx         # 登录页（SSO / 手机号密码 / 邮箱 / 注册）
│   │   ├── callback/page.tsx      # 统一回调（OIDC / 第三方登录、关联与补验证）
│   │   ├── recovery/page.tsx      # 公开的注销恢复页
│   │   ├── sessions/page.tsx      # 兼容路由（重定向到 /）
│   │   ├── sessions/[id]/page.tsx # 会话详情
│   │   ├── tasks/page.tsx         # 任务账本
│   │   ├── knowledge/page.tsx     # 知识库
│   │   ├── library/page.tsx       # 资料库（知识库 + 文件库双标签）
│   │   ├── drive/public/[token]/page.tsx  # 文件库外链公开页
│   │   ├── skills/page.tsx        # 技能中心
│   │   ├── bots/page.tsx          # Bot 管理
│   │   ├── automation/page.tsx    # 定时任务/自动化
│   │   ├── services/page.tsx      # 用户服务配置
│   │   ├── organization/page.tsx  # 组织控制台（组织 owner/admin）
│   │   └── admin/page.tsx         # 平台管理端
│   │
│   ├── components/                # 按业务域分组
│   │   ├── asset-permission-gate.tsx   # 前台 asset 权限门控（AssetPermissionGate / AssetNoPermission / AssetReadonlyHint）
│   │   ├── frontend-route-guard.tsx    # 布局层路由访问门控（按路径校验 asset 读码）
│   │   ├── chat/                  # 会话详情、消息、输入、思考块、计划/交付卡片、tool-use/
│   │   ├── sessions/              # 左栏、会话列表、重命名/删除/分叉
│   │   ├── projects/  tasks/  knowledge/  library/  memory/  skills/  bots/  automation/
│   │   ├── services/  admin/  organization/  settings/
│   │   ├── preview/               # 文件预览
│   │   ├── vnc/                   # 远程桌面
│   │   ├── markdown/              # 统一 Markdown 渲染
│   │   ├── toggles/               # 主题/语言/动效偏好控件
│   │   └── ui/                    # Radix/shadcn 基础组件
│   │
│   ├── lib/
│   │   ├── api/                   # API 客户端（fetch/SSE/Token/类型）
│   │   ├── session/               # SSE 归一化、时间线、等待/完成/交付派生
│   │   ├── access/                # 前台路径 → asset 读码规则表与访问判定
│   │   ├── chat/  files/  local/  bots/  labels/  ui/  config/  identity/  utils/
│   │   └── ...
│   │
│   ├── i18n/                      # 双语字典、翻译/格式化、I18nProvider 与语言解析
│   ├── hooks/                     # use-sessions / use-session-detail / use-task-ledger / use-ui-features / use-asset-permission 等
│   ├── providers/                 # auth / sessions / projects / theme / motion / app-settings
│   ├── config/app.config.ts       # 推荐问题、SSO 路由等
│   └── types/                     # noVNC 与 Web API 类型补充
│
├── public/
├── next.config.ts                 # standalone、allowedDevOrigins、Turbopack dev 缓存关闭
├── vitest.config.ts               # jsdom 测试配置
├── ecosystem.config.cjs           # PM2 模板
├── Dockerfile                     # deps → builder → runner
├── .env.local.example
└── package.json
```

---

## 三、页面与入口

| 路由 | 页面 | 说明 |
|---|---|---|
| `/` | 会话主页 | 左栏导航 + 对话主视图 + 推荐问题 |
| `/login` | 登录 | 统一身份认证（SSO）/ 手机号密码 / 邮箱登录与受配置控制的注册页 |
| `/callback` | 统一回调 | OIDC 换 JWT / 第三方登录、关联与首登补验证 |
| `/recovery` | 账号恢复 | 公开的注销恢复页（邮箱验证码取消注销） |
| `/sessions` | 兼容路由 | 重定向到 `/` |
| `/sessions/[id]` | 会话详情 | SSE 时间线、输入、附件、VNC、文件预览 |
| `/tasks` | 任务账本 | 跨会话任务聚合（受开关控制，`asset.task.overview.read` 门控） |
| `/knowledge` | 知识库 | 库管理、文档导入、分块/向量查看、检索预览 |
| `/library` | 资料库 | 知识库 + 文件库双标签（`LIBRARY_ENABLED` 关闭时退化为知识库） |
| `/drive/public/[token]` | 文件库外链公开页 | 令牌即凭证，仅展示名称/大小/下载 |
| `/skills` | 技能中心 | 目录、安装、收藏、上传、对话提炼 |
| `/bots` | Bot 管理 | Bot 注册表与入站配置（开关） |
| `/automation` | 自动化 | 定时任务、模板任务、例程、执行历史 |
| `/services` | 我的服务 | 用户级 MCP/A2A 配置 |
| `/organization` | 组织控制台 | 组织 owner/admin 的成员、角色、权限目录与审计（开关关闭时回退既有组织管理界面） |
| `/admin` | 平台管理端 | 用户/组织只读、角色/权限、内容治理、技能、MCP/A2A、模型供应商、资料库配额、桌面版本 |

`layout-client.tsx` 的 `AuthGuard` 负责路由守卫：

- 公开路径为 `/login`、`/callback`；未登录访问受保护路由 → `/login`；
- 已登录访问 `/login` → `/`（`/callback` 仍可由已登录用户完成第三方关联）；
- `/admin` 仅平台管理员：组织 owner/admin 访问时重定向 `/organization`（保留查询参数），普通用户回 `/`；
- `/organization` 仅组织 owner/admin：平台管理员重定向 `/admin`，普通用户回 `/`；
- 前台页面由布局层 `FrontendRouteGuard` 按 `@/lib/access/frontend-route-access` 的路径 → asset 读码规则表统一判定，缺码时不挂载页面子节点并提示无权限；
- 页面码、动作码与 asset 读写码门控在视图层执行（见 §5.4）。

---

## 四、核心组件

### 4.1 会话详情（`components/chat/session-detail-view.tsx`）

```
┌─────────────────────────────────────────────────────┐
│ 会话标题栏（标题 + 状态 + 停止按钮）                    │
├─────────────────────────────────────────────────────┤
│ 消息时间线（SSE 实时渲染）                             │
│  ├── 用户消息                                        │
│  ├── 思考块 thought-block（折叠/展开）                 │
│  │   ├── 计划面板 plan-panel                          │
│  │   ├── 工具调用卡片（按工具类型分发）                 │
│  │   └── 过程分组 process-group                        │
│  ├── AI 回复（流式）                                   │
│  ├── 交付摘要卡 delivery-evidence-card                 │
│  └── 文件卡片（附件/上传/本地文件）                     │
├─────────────────────────────────────────────────────┤
│ 输入区（文本框 + 附件 + 发送 + 排队/等待状态条）         │
└─────────────────────────────────────────────────────┘
```

关键组件：

| 组件 | 作用 |
|---|---|
| `thought-block.tsx` | 思考过程折叠；完成会话全部折叠，运行中仅展开活跃块 |
| `plan-panel.tsx` | 计划步骤与进度 |
| `process-group.tsx` | 工具调用过程分组 |
| `tool-use/`（`components/chat/` 与 `preview/`） | 工具结果展示与预览 |
| `wait-status-bar.tsx` | 等待原因/异步任务状态 |
| `queue-status-bar.tsx` | 同会话排队位次 |
| `parallel-dispatch-bar.tsx` | 并行新任务入口 |
| `delivery-evidence-card.tsx` | 交付凭据摘要 |
| `completion-check.tsx` | 完成核对提示 |
| `error-card.tsx` | 统一失败卡片 |
| `sessions/left-panel.tsx` | 全局左栏导航 |
| `vnc/` | 远程桌面（noVNC） |

### 4.2 其他业务面板

| 目录 | 主要组件 |
|---|---|
| `knowledge/` | `knowledge-manager`、`document-import-dialog`、`document-detail-view`、`chunk-form-dialog`、`chunk-vector-dialog` |
| `library/` | `library-shell`、`drive-manager`、`drive-tree`、`drive-editor`、`drive-preview`、`drive-share-dialog`、`drive-quota-bar`、`public-share-view` |
| `memory/` | `memory-manager` |
| `skills/` | `skill-manager` |
| `bots/` | `bot-inbound-panel` |
| `automation/` | `scheduled-task-list`、`template-task-list`、`routine-list`、`execution-history-list`、`task-management-panel` |
| `services/` | `my-services` |
| `admin/` | `system-management-panel`、`admin-nav-tree`、`user-center`、`user-management`、`user-organization-panel`、`user-role-panel`、`user-permission-panel`、`user-plan-panel`、`content-governance`、`skill-management`、`service-management`、`model-provider`、`model-catalog-admin`、`drive-quota-admin`、`desktop-release-manager`、`asset-overview` |
| `organization/` | `organization-entry`、`organization-console`、`organization-navigation` |
| `settings/` | `settings-dialog`、`settings-nav`、`panel-*`（常规/个人主页/我的组织/外观/快捷键/对话流/个性化/记忆/自定义模型/关于） |
| `preview/` | `file-preview-panel`、`tool-preview-panel`、`pdf-preview`、`resizable-panel` |
| `toggles/` | `theme-toggle`、`locale-toggle`、`motion-toggle` |
| `markdown/` | 统一 Markdown 渲染组件 |

---

## 五、API 与认证

### 5.1 API 地址解析

前端不硬编码后端地址，按环境解析（`src/lib/api/fetch.ts`）：

| 环境 | 未设置 `NEXT_PUBLIC_API_BASE_URL` 时 | 说明 |
|---|---|---|
| 开发（`next dev`） | `http://localhost:8000/api` | 本机兜底；跨机器访问用 `ui/.env.local` 覆盖 |
| 生产构建 | `/api` | 同源相对路径，经 Nginx 反代 |

常用环境变量：

| 变量 | 用途 |
|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | 浏览器侧 API 根地址 |
| `INTERNAL_API_BASE_URL` | 服务端布局读取配置用（优先于 public） |
| `NEXT_PUBLIC_APP_NAME` / `NEXT_PUBLIC_APP_NICKNAME` | 品牌名与智能体昵称 |
| `NEXT_DEV_ORIGIN` | dev server 放行的局域网来源（逗号分隔） |

本地示例（`ui/.env.local`）：

```bash
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
NEXT_DEV_ORIGIN=localhost
```

### 5.2 SSO 登录流程

```
未登录 → /login
  → GET /auth/sso/config（后端返回 IdP 授权地址）
  → 跳转 IdP 登录
  → 回调 /callback?code=...
  → POST /auth/sso/callback 换取 JWT
  → access_token / refresh_token 存 localStorage
  → 后续请求携带 Authorization: Bearer
```

- access token 过期前自动调用 `/auth/refresh`；
- 请求时上报当前 `Origin` 作为 `callback_uri`，后端匹配内外网回调白名单；
- 认证失效统一由 `fetch.ts` 处理，必要时重定向 SSO 登录。

### 5.3 API 客户端模块

| 模块 | 作用 |
|---|---|
| `fetch.ts` | 请求封装、Token 注入/刷新、`ApiError`、SSE 创建与解析 |
| `auth.ts` | 登录/注册/SSO/第三方/注销与恢复 |
| `session.ts` / `session-queue.ts` | 会话 CRUD、聊天、排队 |
| `file.ts` | 上传/下载/直链 |
| `drive.ts` | 资料库-文件库（目录/文件/分享/外链/配额管理） |
| `config.ts` | 应用配置 |
| `models.ts` | 模型目录与个人模型 |
| `features.ts` | 前端功能开关快照 |
| `admin.ts` | 管理端 |
| `organization.ts` | 组织控制台独立请求层（只访问 `/organization/**`） |
| `bots.ts` | Bot |
| `knowledge.ts` | 知识库 |
| `memory.ts` | 记忆 |
| `project.ts` | 项目 |
| `skill-center.ts` | 技能中心 |
| `system-settings.ts` | 系统设置 |
| `task.ts` / `task-ledger.ts` | 任务与账本 |
| `user-services.ts` | 用户服务配置 |
| `user-settings.ts` | 用户个性化偏好 |
| `types.ts` | 共享类型与事件类型 |

### 5.4 权限与页面门控

> 完整权限模型、后端策略表与扩展清单见 [07-permission-framework.md](./07-permission-framework.md)；此处为前端开发速查。

- 权限判定统一使用 `useAuth().can(code, orgId?)`；单动作按钮可用 `PermissionGate code="..."` 包裹。`super_admin` 的 `can()` 恒真。
- **页面码控入口**：`page.admin.*`（`admin-navigation.ts` / `user-center-nav.ts`）与 `page.organization.*`（`organization-navigation.ts`）只控制导航、分区与布局可见性，并叠加功能开关（如资料库关闭隐藏配额视图）。
- **三态门控**：无读码时不发起对应读取请求并显示无权限提示；仅有读码时只读展示、禁用输入并隐藏写入口；读写码齐备才允许提交。前端隐藏不作为权限边界，服务端按同一动作码校验。
- **前台资产权限（`asset.*`）**：任务、任务总览、自动化、知识库/文件库、技能、Bot、我的服务与对话内知识库/技能入口使用 `useAssetPermission(readCode, writeCode?)` + `AssetPermissionGate` / `AssetReadonlyHint` 做三态门控；布局层 `FrontendRouteGuard` 按 `@/lib/access/frontend-route-access` 的路径规则拦截直接访问，导航与快捷键按同一读码过滤。`asset.*` 码按方案 A 仅作 UI 门控，不登记后端 `ROUTE_POLICIES`。作用域规则：平台内置 `user` 角色勾选的 `asset.*` 决定平台上限与组织端可配置范围；用户处于组织作用域时取「组织授予 ∩ 平台 user 上限」，无有效组织时回退平台权限。完整矩阵见 [07-permission-framework.md](./07-permission-framework.md) §8.5 与 `.specs/FRONTEND_GUIDE.md` §3.3.3。
- **身份布尔边界**：`isSuperAdmin` / `isPlatformAdmin` 仅用于超管专属路由（如计划订阅、待注销处置、平台角色授予、组织创建/删除、高敏配置）或既有服务层不变量，不得替代可委派动作码。
- **组织路由**：`/organization` 入口由 `organization-entry.tsx` 装配；`ORGANIZATION_CONSOLE_ENABLED` 关闭时组织管理员回退 `UserCenter` 组织模式，平台管理员进入控制台时展示禁用说明。控制台的请求层只用 `@/lib/api/organization`，不请求 `/admin/**`。

---

## 六、SSE 事件处理

### 6.1 事件类型

```ts
type SSEEventType =
  | "message" | "title" | "plan" | "step" | "tool"
  | "wait" | "done" | "error" | "file"
  | "skill" | "skill_suggestion" | "queued";
```

后端返回 `{ event, data }`，前端在 `lib/session/session-events.ts` 归一化为 `{ type, data }` 后进入时间线。

### 6.2 消息流式渲染

```ts
interface MessageEventData {
  role: "user" | "assistant";
  message: string;
  is_streaming: boolean; // true=增量片（仅 SSE，不写库）
  is_final: boolean;     // true=终态最终答案（写库）
  is_thinking: boolean;  // true=思考内容增量
  is_ask?: boolean;      // true=向用户提问
}
```

渲染策略：

- `is_streaming=true`：追加到当前气泡，不写库；
- `is_thinking=true`：路由到"思考中"区域；
- `is_final=true`：替换为完整内容，作为终态；
- 心跳消息（`is_heartbeat` 或已知前缀，`is_streaming=true`）不进入时间线，只更新底部状态行。

### 6.3 断连恢复与保活

- 支持 SSE 标准 `Last-Event-ID`：断连重连时服务端补发期间事件；
- 连接保活由 `EventSourceResponse(ping=15)` 的 comment 帧处理；
- Shell 流式输出、异步任务等待等中间事件仅推 SSE，不写库。

### 6.4 功能开关

前端通过 `GET /api/app-config/features` 拉取开关快照（`use-ui-features.ts`）：

- 一次拉取 + 模块级缓存；
- 请求失败静默回落 `DEFAULT_UI_FEATURES`，不重试、不打扰；
- 只读投影/展示类默认开启，执行/并发/写入类默认关闭；`LIBRARY_ENABLED`、`SUBSCRIPTION_PLAN_ENABLED`、`MODEL_CHAT_SELECTOR_ENABLED` 等默认开启，`ORGANIZATION_CONSOLE_ENABLED` 默认关闭；
- 关闭时对应入口与请求均不出现（零影响）；`organization_console` 关闭时 `/organization` 展示禁用说明或回退既有组织界面。

---

## 七、状态管理

- **Provider**：`AuthProvider`、`SessionsProvider`、`ProjectsProvider`、`ThemeProvider`、`MotionProvider`、`AppSettingsProvider`、`I18nProvider`。
- **Hooks**：`use-sessions`、`use-session-detail`、`use-task-ledger`、`use-ui-features`、`use-chat-flow-prefs`、`use-chat-model-selection`、`use-model-favorites`、`use-session-send-queue`、`use-shortcut-bindings` 等。
- **纯逻辑模块**：`session/session-events.ts`、`session/session-status.ts`、`session/session-completion.ts`、`files/file-preview.ts` 等，便于单测；`i18n/` 提供双语字典与合规检查。
- 会话切换使用 `key={session.id}` 防状态残留；滚动使用 `ResizeObserver` 在异步渲染稳定后触底。

---

## 八、开发规范

### 8.1 本地启动

```bash
cd ui
pnpm install
pnpm dev          # 默认 http://localhost:3000（端口见 ui/package.json 的 dev 脚本）
```

如需其他端口：`pnpm dev -- -p 3001`。

### 8.2 构建与检查

```bash
pnpm build          # 生产构建（standalone）
pnpm start          # 生产启动
pnpm lint           # ESLint
pnpm lint:i18n      # i18n 中文残留扫描
pnpm test           # Vitest
pnpm test:watch     # 监听
pnpm exec tsc --noEmit
```

### 8.3 组件与样式

- **基础组件**：放 `src/components/ui/`，遵循 shadcn/Radix 组合方式。
- **业务组件**：按域放 `src/components/<域>/`，不跨域堆放。
- **Hooks**：`use-kebab-case.ts` 文件，导出 `useCamelCase`。
- **权限门控**：单动作 / 读码门控使用 `PermissionGate`、`useAssetPermission` 与 `AssetPermissionGate`；布局层统一走 `FrontendRouteGuard`，不复制路径规则。
- **许可文件头**：新增 `.ts` / `.tsx` / `.css` 等源码文件必须携带 Apache 2.0 许可文件头（样板见 `LICENSE` 附录），`'use client'` 等指令注释保持在其后。
- **样式**：Tailwind 工具类优先；主题色通过 CSS 变量（`--background`、`--foreground` 等）；暗色/亮色由 `next-themes` 切换。
- **响应式**：使用 `sm:` / `md:` / `lg:` 断点。
- **文案**：品牌名/昵称从配置或环境变量读取，不硬编码。

### 8.4 测试

- 测试文件与源码同目录：`*.test.ts` / `*.test.tsx`。
- 优先覆盖纯逻辑（事件归一化、状态推导、文件预览、VNC URL）。
- 组件测试使用 Testing Library + jsdom。

### 8.5 约束

- 契约只增不改：SSE 新字段必须可选有默认，前端必须降级。
- 不得在前端绕过 API 客户端直接发请求。
- 用户可见文案（含 toast/placeholder/aria-label）统一来自 `@/i18n`：先写 `en-US` 源，再补 `zh-CN` 译文，禁止组件内新增中文字面量。
- 权限准入遵循 §5.4：页面码控入口 → 读码控加载 → 写码控操作；禁止用身份布尔替代可委派动作码。
- 新增页面/组件后同步更新 `ui/README.md` 与对应目录说明。
- 代码改动后清理未使用的组件/导入/类型/样式。

---

## 九、部署形态

| 形态 | 方式 | 说明 |
|---|---|---|
| 开发 | `pnpm dev` | 本地 HMR，API 指向 `${NEXT_PUBLIC_API_BASE_URL}` |
| 生产容器 | `./deploy.sh production` | `ui` 服务由 `docker/docker-compose.prod.yml` 提供，Nginx 反代 `/api` |
| 非容器 | `pnpm build && pm2 start ecosystem.config.cjs` | PM2 启动 standalone 产物 |

Dockerfile 采用 `deps → builder → runner` 三阶段，构建参数 `NEXT_PUBLIC_API_BASE_URL=/api`，运行 `standalone/server.js`。

---

## 十、常见问题

| 问题 | 原因 | 解决 |
|---|---|---|
| 登录后无响应 | API 地址错误 | 检查 `NEXT_PUBLIC_API_BASE_URL` 与后端端口 |
| SSE 断开 | 代理缓冲/超时 | 确认 Nginx `/api/` 关闭缓冲、超时足够 |
| 局域网 HMR 失效 | Next 16 来源拦截 | 在 `ui/.env.local` 配置 `NEXT_DEV_ORIGIN` |
| 会话切换残留 | 组件未重置 | 确认 `key={session.id}` |
| 管理端空白 | 非平台管理员或缺少页面码 | 平台管理员进 `/admin`、组织 owner/admin 进 `/organization`；确认页面码与读码门控 |
| 新入口不显示 | 功能开关关闭 | 检查 `/api/app-config/features` 与后端环境变量 |

---

## 十一、相关文档

- [01-architecture-overview.md](./01-architecture-overview.md) — 架构总览
- [02-backend-development.md](./02-backend-development.md) — 后端开发指南
- [04-deployment-operations.md](./04-deployment-operations.md) — 部署运维指南
- [05-local-debugging.md](./05-local-debugging.md) — 本地调试指南
- [06-project-structure.md](./06-project-structure.md) — 项目结构参考
- [07-permission-framework.md](./07-permission-framework.md) — 权限框架指南（前端门控 / 组织控制台）
