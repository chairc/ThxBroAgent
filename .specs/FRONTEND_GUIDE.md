# 前端开发规范（`ui/`）

> 定位：[CONSTITUTION.md](./CONSTITUTION.md) §3"前端约束"的展开细则，工具无关（Cursor / Trae / Claude Code 一律以本文件为准）。
> 优先级：本文件 > 既有代码习惯 > 个人偏好。与 CONSTITUTION 冲突时以 CONSTITUTION 为准；与代码实际实现冲突时，先判定是规范过期还是代码偏离，再改对应一方，不得两边都留着。

***

## 1. 技术栈

| 项      | 选型                                  |
| ------ | ----------------------------------- |
| 框架     | Next.js 16.1.6（App Router）          |
| 语言     | TypeScript 5（`strict: true`）        |
| UI 运行时 | React 19.2.3                        |
| 样式     | Tailwind CSS 4                      |
| 组件库    | shadcn/ui（new-york style）+ Radix UI |
| 图标     | Lucide React                        |
| 测试     | Vitest + Testing Library            |

升级以上任一项属 L3，需先出规格并评审（见 CONSTITUTION C10 与 [README](./README.md) §4）。

## 2. 代码规范

### TypeScript

- 使用严格模式（`strict: true`）。
- 优先用 `type` 而非 `interface`（除非需要声明合并 / 扩展）。
- 组件 props 用 `Readonly<{}>` 或 `React.ComponentProps<"element">`。
- 禁止 `any`，必要时用 `unknown` 再收窄。
- 路径别名 `@/*` 指向 `./src/*`。

### React / Next.js

- 只用函数式组件与 Hooks。
- 服务端组件优先，仅在需要交互时加 `"use client"`。
- 组件文件用 PascalCase 或 kebab-case，与现有 `src/components/chat/*.tsx` 保持一致，不混用。
- 统一**命名导出**：`export { Component }`，不用 `default`。
- 遵循 App Router 约定（`page.tsx`、`layout.tsx`）。

### 组件开发

- UI 基础组件放 `@/components/ui/`，业务组件放 `@/components/`。
- 用 `cn()` 合并 Tailwind 类名。
- 用 `class-variance-authority`（CVA）定义组件变体。
- Radix UI 组件用 `asChild` 模式支持组合。
- 只用 shadcn 组件；缺失时先安装到 `@/components/ui/`，不自造基础组件。

### 样式规范

- 只用 Tailwind 工具类，配合 `cn(baseClasses, conditionalClasses)`。
- 颜色 / 间距走 `globals.css` 里的 CSS 变量，不写魔法值。
- 必须支持暗色模式（`dark:` 前缀）。

### 文件组织

| 类型     | 路径                                 |
| ------ | ---------------------------------- |
| 页面     | `src/app/**/page.tsx`              |
| 布局     | `src/app/**/layout.tsx`            |
| 组件     | `src/components/**/*.tsx`          |
| 工具函数   | `src/lib/**/*.ts`                  |
| Hooks  | `src/hooks/**/*.ts`                |
| 类型     | `src/types/**/*.ts`                |
| UI 设计稿 | `ui/docs/design/`（按需创建，按页面/模块分子目录） |

设计稿只提交轻量参考图（PNG/JPG）；Figma/Sketch/PSD 等大体积源文件通过在线链接引用。注意 `**/docs/` 被 `.gitignore` 屏蔽，确需入库时用 `git add -f`。开发组件时参照 `docs/design/` 还原 UI。

### 代码质量

- 遵循 ESLint（Next.js core-web-vitals + TypeScript）规则。
- 组件单一职责，保持简洁。
- 变量与函数名要有语义，必要时补类型注解。
- 不写复述代码的注释，代码应自解释。

### 导入顺序

1. React / Next.js 核心
2. 第三方库
3. 内部组件（`@/components`）
4. 工具函数与 Hooks（`@/lib`、`@/hooks`）
5. 类型定义
6. 样式文件

### 国际化（i18n）

- 源语言 `en-US`：字典模板与类型基准；`zh-CN` 为译文，`satisfies Messages` 保证键集合一致。
- 目录：`src/i18n/`（`config` / `types` / `translate` / `format` / `client` / `server` / `provider`），字典按域拆分在 `src/i18n/messages/{en-US,zh-CN}/`。
- 用法：组件内 `const { t } = useI18n()`；纯逻辑用 `translate(resolveClientLocale(), key, params)`；日期/数字/时长走 `i18n/format.ts` 的 `Intl` 封装。
- 键命名 `域.组件.语义`（如 `nav.sessions.newSession`）；占位符 `{name}` 中英同名；复数统一 `{count}` 模板。
- 新增文案：先写 `en-US` 英文源，再补 `zh-CN` 逐字中文；缺键或多键会在 `tsc` 阶段失败。
- 语言派生：`i18n_enabled=false` → 强制 `zh-CN`；否则 Cookie `NEXT_LOCALE` → `/app-config/ui.default_locale` → `en-US`。
- 请求语言由 `lib/api/fetch.ts` 统一注入 `X-Locale` / `Accept-Language`，组件内不拼 header。
- 不翻译：代码注释与日志、用户内容、Agent 产物、接口数据；禁止以文案文本做业务分支（错误分类看 `ApiError.code`）。
- 界面语言 ≠ Agent 回复语言：前端 locale（`NEXT_LOCALE`）只影响 UI 文案；Agent 回复跟随用户提问语言（后端 `REPLY_LANGUAGE_MODE`），前端不注入、不改写 Agent 内容。
- 门禁：`pnpm lint:i18n`（`ui/scripts/check-i18n.mjs`，零依赖）扫描中文残留，白名单须写理由；`pnpm test` 含 parity / source 一致性测试。

### 性能

- 依赖 Next.js 自动代码分割。
- 大组件用 `dynamic()` 动态导入。
- 图片用 `next/image`。
- 避免无必要的客户端组件。

## 3. 权限规范（RBAC）

> 上位硬约束见 [CONSTITUTION.md](./CONSTITUTION.md) §2.2；本节给出页面、动作码与前后端门控的展开规范。
> 代码权威来源：`api/app/interfaces/http/authz/policy.py`（路由策略与超管专属名单）、`ui/src/components/admin/admin-navigation.ts`（系统管理页面码）、`ui/src/components/admin/user-center-nav.ts`（用户中心页面码）、`ui/src/components/organization/organization-navigation.ts`（组织控制台页面码）。三者与本节不一致时，以代码为准并同步修正文档。

### 3.1 基本模型

| 概念 | 规则 |
| --- | --- |
| 身份 `users.role` | `super_admin` 直通（`can()` 与路由策略恒真）；`admin` 为平台管理员，有效码 = 平台角色 `admin` 的权限码 ∪ 平台级授予；`user` 为普通用户（含组织 owner/admin），有效码强制剔除 `page.admin.*` / `admin.*` |
| 页面码 | `page.admin.<page>` 控平台管理页 / 分区入口；`page.organization.<page>` 控组织控制台分区。只用于前端导航与分区裁剪（叠加功能开关），**不作为 API 鉴权依据** |
| 动作码 | `admin.*` / `asset.*` / `billing.*` / `org.*` 等资源动作码，同时约束路由策略（后端唯一边界）与前端内容 / 按钮显隐 |
| 作用域 | `platform` 与 `organization` 隔离：平台级接口不并入组织授予；组织接口要求目标组织 + active 成员关系（`organization` GET 路由可带 `platform_admin_readonly`，允许平台管理员跨组织只读）；组织目录与角色不得出现 `admin.*` / `page.admin.*` |
| 服务层不变量 | 超管账户保护、对象归属 / ACL、服务授权、订阅权益、`super_admin` 角色只读、平台角色授予超管专属、角色写入权限子集校验均由服务层执行，不由页面码或动作码替代 |

### 3.2 后端路由策略与不可委派边界

- 每个管理前缀路由（`/admin/**`、`/app-config/**`）必须在 `ROUTE_POLICIES` 登记 `(method, path 模板)` → `动作码 + 作用域`，或进入 `ADMIN_PREFIX_EXEMPTIONS` 显式豁免；路径模板不含 `/api` 前缀。全局依赖 `enforce_route_permission` 统一执行，禁止新增或恢复 `require_admin` / `require_super_admin` 身份守卫。
- 执行顺序：`super_admin` 身份直接放行 → `SUPER_ADMIN_ONLY_ROUTES` 命中则拒绝非超管 → 按作用域校验成员关系与有效权限码。`PERMISSION_ENFORCE_MODE` 缺省 `on`；`shadow` 仅记录 would-deny 日志、不拒绝请求，非法值回退 `on`。
- `SUPER_ADMIN_ONLY_ROUTES` 是**路由级**名单（同一动作码可能同时覆盖可委派与超管专属路由）。当前包含：高敏平台配置（`system-settings` 读写、`email-config` 写 / 测试、`identity-providers` 全部、`POST /app-config/auth`）、平台治理（计划读写与分配、平台角色授予、用户注销处置、用户 A2A 权限、组织创建 / 删除 / 订阅）、服务与资产不可委派写（`/admin/mcp-servers` 与 `/admin/a2a-servers` 创建 / 编辑 / 删除、Bot / 用户服务转移、资产总览 / 孤儿资产 / 技能归档）。
- 平台角色 CRUD（`POST /admin/roles`、`PUT|DELETE /admin/roles/{role_id}`）按 `admin.roles.write` 生效，非超管写入权限码必须是自己平台有效权限码的子集；`super_admin` 角色只读；平台 / 组织角色端点作用域隔离；平台角色授予 `PUT /admin/users/{user_id}/roles` 仍为超管专属。
- 目标保护：`_check_super_admin_protection` 阻止修改超管账户的角色 / 状态 / 密码与删除；非超管不可查看超管会话。高敏配置（品牌 / 导航 / 登录方式 / SMTP / 身份源写）保持超管专属，`admin.settings.read/write` 当前仅委派 Agent 配置、模型目录、桌面发布。
- 新增 / 修改路由必须同步：策略表条目（或豁免理由）、`super_admin_only` 判定、服务层不变量与权限子集校验、策略覆盖 / 执行器测试。

### 3.3 页面与动作码矩阵（现行）

| 页面 / 分区 | 页面入口码 | 读取动作码 | 写入 / 管理动作码 | 边界与依赖说明 |
| --- | --- | --- | --- | --- |
| 用户管理（平台） | `page.admin.users` | `admin.users.read` | `admin.users.write` | 超管账户不可改角色 / 状态 / 密码 / 删除；非超管不可看超管会话；角色名依赖 `admin.roles.read`；MCP 密钥弹窗 `asset.mcp.read/write`；A2A 权限、待注销处置、平台角色授予超管专属 |
| 角色管理（平台） | `page.admin.roles` | `admin.roles.read`；权限目录 `admin.permissions.read` | `admin.roles.write` | 非超管只能授予自身拥有的平台码；`super_admin` 角色只读；平台角色授予以超管专属；平台控制台切到组织角色时走 `org.read` / `org.role.manage` |
| 权限管理（平台） | `page.admin.permissions` | `admin.permissions.read` | `admin.roles.write`（分配角色权限） | “分配权限”还需 `admin.roles.read` 加载角色列表；组织模式使用 `org.read` / `org.role.manage` |
| 组织管理（平台） | `page.admin.organizations` | 列表 `admin.users.read`；详情 / 成员 `org.read`（平台管理员可跨组织只读） | 创建 / 删除 `admin.users.write`（超管专属）；成员与组织角色通过组织端点 `org.member.invite` / `org.member.remove` / `org.user.write` / `org.role.manage` | 平台管理员默认只读；写操作保持超管专属或组织成员权限；订阅相关走 `billing.plan.manage` / `org.plan.manage` |
| 资产总览 | `page.admin.assets` | `GET /admin/assets/overview`（`admin.users.read`） | — | 接口在超管专属名单；页面码仅超管默认持有 |
| 孤儿资产 | `page.admin.orphans` | `GET /admin/assets/orphans`（`admin.users.read`） | `POST /admin/assets/orphans/skills/archive`（`asset.skill.write`） | 读写接口均在超管专属名单 |
| 服务管理 | `page.admin.services` | `asset.mcp.read` / `asset.a2a.read`；服务使用情况 `admin.users.read` | `asset.mcp.write` / `asset.a2a.write` | `/admin/mcp-servers`、`/admin/a2a-servers` 的创建 / 编辑 / 删除与用户服务转移超管专属；启用切换与 `/app-config/*` 配置路由按写码判定；转移按钮保留超管身份判断 |
| 技能管理 | `page.admin.skills` | `asset.skill.read` | `asset.skill.write`（发布、内容、启停、审核） | 页面码控入口；动作码由接口策略强制 |
| 内容治理 | `page.admin.content` | `admin.users.read`（记忆 / 技能列表） | `admin.content.write`（归档） | 页面码控入口 |
| 内容审核 | `page.admin.reviews` | `asset.skill.read` | `asset.skill.write`（通过 / 拒绝） | 页面码控入口 |
| Bot 管理 | `page.admin.bots` | `asset.bot.read`（当前消费点 `GET /bots/shadow-diff`） | Bot 转移 `admin.users.write`（超管专属） | 其余 Bot 写接口按既有 ACL / 策略；超管专属入口隐藏 |
| 模型接入 | `page.admin.model` | `admin.settings.read` | `admin.settings.write` | 全部 `/app-config/models*` 可委派 |
| 工具包 | `page.admin.toolpacks` | `asset.mcp.read` | —（当前只读） | `/admin/tool-packs`、`/admin/tool-loading` |
| 桌面发布 | `page.admin.releases` | `admin.settings.read` | `admin.settings.write` | `/admin/desktop-releases` |
| 云盘配额 | `page.admin.drivequota` | `admin.drive.read` | `admin.drive.write` | 受资料库开关控制显示；全局默认配额与单用户配额使用同一组码；不再依赖超管专属 `system-settings` |
| 通用配置 | `page.admin.config` | Agent 标签 `admin.settings.read` | Agent 标签 `admin.settings.write` | 品牌 / 导航 / 登录方式 / SMTP / 身份源仍为超管专属（前端保留 `isSuperAdmin` 分支） |
| 订阅计划（用户中心附加） | 无页面码；超管专属 + `subscription_plan` 开关 | `billing.plan.manage` | `billing.plan.manage`；组织订阅 `org.plan.manage` | 计划与用户订阅接口在超管专属名单；仅超管可见 |
| 组织控制台（独立 `/organization`） | `page.organization.overview` / `members` / `roles` / `permissions` / `audit` | `org.read` / `org.user.read` 等 | `org.write` / `org.member.invite` / `org.member.remove` / `org.user.write` / `org.role.manage` / `org.audit.read` | 仅组织 owner / admin 使用，请求 `/organization/**`，不得包含平台码 |

> 前端三态门控现状：用户管理、角色 / 权限面板、通用配置 Agent、模型目录、桌面发布、云盘配额已按“无读码不请求并提示 / 只读隐藏写入口 / 读写可操作”实现；服务、技能、内容、审核等页面当前由页面码控入口、动作码由后端强制，前端按钮尚未逐项按写码裁剪，新增交互时应按 §3.4 补齐。

### 3.4 前端门控规则

- 统一使用 `useAuth().can(code, orgId?)`；单动作按钮可用 `PermissionGate code="..."` 包裹。`super_admin` 的 `can()` 恒真，无需再写 `isSuperAdmin || ...` 冗余分支。
- **三态标准**：
  1. 无读码：不发起对应读取请求，渲染明确的“无权限”提示（如 `admin.*.noReadPermission`），不得依赖后端 403 兜底或 shadow 放行来展示数据。
  2. 仅有读码：渲染数据，禁用输入、隐藏保存 / 删除 / 重算等写入口，并显示只读提示（如 `*.readonlyHint`）。
  3. 读 + 写码：允许提交，服务端仍按同一动作码校验，前端隐藏不构成安全边界。
- 页面入口只判断 `page.admin.*` / `page.organization.*` 与功能开关；读取码、写入码与附属目录码分层判断。典型依赖：角色页目录需 `admin.permissions.read`、权限面板分配需 `admin.roles.write` + `admin.roles.read`、用户详情平台角色列表需 `admin.roles.read`。
- 身份布尔仅用于**超管专属路由 / 既有服务层不变量**：如计划与订阅、待注销处置、A2A 权限、平台角色授予、组织创建删除、服务转移、高敏配置分区，以及平台管理员 MCP 仅密钥模式。不得用 `isPlatformAdmin` / `isSuperAdmin` 隐藏或放行本应由 `admin.*.write` 控制的可委派操作。
- 受保护账户：非超管不展示超管行的编辑 / 删除 / 查看会话入口（后端同步拒绝）。
- 每次新增页面 / 动作 / 权限门控需同步：`en-US` 与 `zh-CN` 文案、权限目录标签映射、组件测试（无读 / 只读 / 读写三态）、策略与执行器测试，并更新 §3.3 矩阵。

### 3.5 权限相关变更检查表

1. 权限码：新增动作码 / 页面码需补迁移或种子、权限目录元数据（`surface` / `category` / 可分配范围）与 `permission-label.ts` 中英文案；退役码需清理模板与引用。
2. 路由：新管理路由必须登记 `ROUTE_POLICIES`；不可委派能力加入 `SUPER_ADMIN_ONLY_ROUTES` 并在前端保留超管判断；禁止身份守卫。跑 `test_permission_policy_coverage.py`、`test_permission_enforcer_modes.py`。
3. 服务：写操作补齐目标保护、作用域隔离与权限子集校验（平台 `ensure_platform_permission_subset`、组织 `ensure_permission_subset`），并覆盖正反例单测。
4. 前端：页面码入口 → 读码加载 → 写码操作三态；无读 / 只读有明确文案；更新 `README.md` 与本节目录矩阵；跑 `pnpm test`、`pnpm exec tsc --noEmit`、`pnpm lint:i18n`。
5. 规格：若实现与既有 spec 不一致，回写偏差记录（C9），并同步本节矩阵与 `CONSTITUTION.md` §2.2。

## 4. 后端接口契约（前端消费视角）
- **Base URL**：`http://localhost:8000/api`
- **OpenAPI**：`http://localhost:8000/openapi.json`
- **统一响应体**：`{ code: number, msg: string, data: T | null }`

> 以下接口表是**前端已消费接口的快照**，不追求穷举。接口的权威来源是 `api/app/interfaces/` 的路由实现与 `/openapi.json`；两者与本节不一致时，以代码为准并同步修正本节。
> 任何接口 / SSE 事件的增删改受 CONSTITUTION C2 约束：只增不改，新增字段必须可选且有默认值，前端解析必须降级。

### 状态模块

| 方法  | 路径        | 说明                                 |
| --- | --------- | ---------------------------------- |
| GET | `/status` | 系统健康检查（postgres / redis / fastapi） |

### 设置模块

| 方法   | 路径                                              | 说明            |
| ---- | ----------------------------------------------- | ------------- |
| GET  | `/app-config/llm`                               | 获取 LLM 配置     |
| POST | `/app-config/llm`                               | 更新 LLM 配置     |
| GET  | `/app-config/agent`                             | 获取 Agent 通用配置 |
| POST | `/app-config/agent`                             | 更新 Agent 通用配置 |
| GET  | `/app-config/mcp-servers`                       | 获取 MCP 服务器列表  |
| POST | `/app-config/mcp-servers`                       | 新增 MCP 服务配置   |
| POST | `/app-config/mcp-servers/{server_name}/delete`  | 删除 MCP 服务     |
| POST | `/app-config/mcp-servers/{server_name}/enabled` | 更新 MCP 启用状态   |
| GET  | `/app-config/a2a-servers`                       | 获取 A2A 服务器列表  |
| POST | `/app-config/a2a-servers`                       | 新增 A2A 服务器    |
| POST | `/app-config/a2a-servers/{a2a_id}/delete`       | 删除 A2A 服务     |
| POST | `/app-config/a2a-servers/{a2a_id}/enabled`      | 更新 A2A 启用状态   |

> 权限码：Agent 配置（`/app-config/agent`）为 `admin.settings.read/write`；MCP / A2A 服务配置为 `asset.mcp.read/write`、`asset.a2a.read/write`；通用配置中的品牌 / 导航 / 登录 / SMTP / 身份源与 MCP / A2A 部分写路由仍按 `SUPER_ADMIN_ONLY_ROUTES` 超管专属，详见 §3.3。

### 用户与组织（组织 / RBAC / 订阅计划）

> 接口鉴权以 RBAC 路由策略为准（页面码 / 动作码与前端门控见 §3）；下表为前端已消费接口快照。组织与 RBAC 接口受 `GET /app-config/features.org_rbac` 门控，计划接口受 `subscription_plan` 门控；开关关闭时接口返回 404。

| 方法   | 路径                                                    | 说明                       | 权限码 / 准入 |
| ---- | ----------------------------------------------------- | ------------------------ | --------- |
| GET  | `/admin/organizations`                                | 组织列表（分页 + 关键词 + 状态）      | `admin.users.read`（platform） |
| POST | `/admin/organizations`                                | 新建组织（自动加入属主并授予 owner）    | `admin.users.write`；超管专属 |
| PUT  | `/admin/organizations/{org_id}`                       | 改名 / 归档 / 转移属主           | `org.write`（organization，需成员关系） |
| GET  | `/admin/organizations/{org_id}/members`               | 成员列表（含组织内角色）             | `org.read`；平台管理员可只读跨组织查看 |
| POST | `/admin/organizations/{org_id}/members`               | 添加成员并授予组织内角色             | `org.member.invite` |
| DELETE | `/admin/organizations/{org_id}/members/{user_id}`   | 移除成员（同时撤销组织内角色）         | `org.member.remove` |
| GET  | `/admin/permissions`                                  | 权限码目录（只读，按分类分组）          | `admin.permissions.read` |
| GET  | `/admin/roles?org_id=`                                | 角色列表（空 org_id 返回系统模板）    | `admin.roles.read`（platform） |
| POST | `/admin/roles`                                        | 新建平台角色（组织角色走 `/organization/**`） | `admin.roles.write`；非超管受自身权限子集限制 |
| PUT  | `/admin/roles/{role_id}`                              | 更新角色（权限码全量覆盖；`super_admin` 角色只读） | `admin.roles.write`；非超管受自身权限子集限制 |
| DELETE | `/admin/roles/{role_id}`                            | 删除自定义角色（系统角色 / 占用中拒绝） | `admin.roles.write` |
| PUT  | `/admin/users/{user_id}/roles`                        | 覆盖用户在指定作用域内的角色授予        | `admin.roles.write`；超管专属 |
| GET  | `/admin/users/{user_id}/effective-access?org_id=`     | 有效权限 + 有效权益（只读预览，不参与鉴权） | `admin.users.read` |
| GET  | `/admin/plans`                                        | 计划列表 + 权益矩阵              | `billing.plan.manage`；超管专属 |
| PUT  | `/admin/plans/{plan_key}`                             | 更新计划与权益（值必须是标量）         | `billing.plan.manage`；超管专属 |
| PUT  | `/admin/users/{user_id}/subscription`                 | 分配用户订阅                   | `billing.plan.manage`；超管专属 |
| PUT  | `/admin/organizations/{org_id}/subscription`          | 分配组织订阅（解析时优先于用户订阅）      | `org.plan.manage`；超管专属 |

### 文件模块

| 方法   | 路径                          | 说明                        |
| ---- | --------------------------- | ------------------------- |
| POST | `/files`                    | 上传文件（multipart/form-data） |
| GET  | `/files/{file_id}`          | 获取文件信息                    |
| GET  | `/files/{file_id}/download` | 下载文件                      |

### 会话模块

| 方法   | 路径                                                  | 说明            |
| ---- | --------------------------------------------------- | ------------- |
| GET  | `/sessions`                                         | 获取会话列表        |
| POST | `/sessions`                                         | 创建新会话         |
| POST | `/sessions/stream`                                  | 流式获取会话列表（SSE） |
| GET  | `/sessions/{session_id}`                            | 获取会话详情        |
| POST | `/sessions/{session_id}/chat`                       | 发起聊天请求（SSE）   |
| POST | `/sessions/{session_id}/stop`                       | 停止会话          |
| POST | `/sessions/{session_id}/delete`                     | 删除会话          |
| POST | `/sessions/{session_id}/clear-unread-message-count` | 清除未读消息数       |
| GET  | `/sessions/{session_id}/files`                      | 获取会话文件列表      |
| POST | `/sessions/{session_id}/file`                       | 查看沙箱文件内容      |
| POST | `/sessions/{session_id}/shell`                      | 查看 Shell 输出   |

### SSE 事件类型

聊天接口（`POST /sessions/{session_id}/chat`）返回以下事件：

| 事件        | 说明                                         |
| --------- | ------------------------------------------ |
| `message` | 消息事件（含 role / message / attachments）       |
| `title`   | 会话标题更新                                     |
| `plan`    | 计划事件（含 steps 列表）                           |
| `step`    | 步骤事件（含 id / status / description）          |
| `tool`    | 工具调用事件（含 name / function / args / content） |
| `wait`    | 等待用户输入                                     |
| `done`    | 流结束                                        |
| `error`   | 错误事件                                       |

解析入口集中在 `@/lib/api/*` 与 `@/lib/session/session-events.ts`，组件内不得直接拼 URL 或自行解析 SSE。

### 关键枚举值

- **SessionStatus**：`pending` | `running` | `waiting` | `completed`
- **ExecutionStatus**：`pending` | `running` | `completed` | `failed`
- **ToolEventStatus**：`calling` | `called`
- **MCPTransport**：`stdio` | `sse` | `streamable_http`

## 5. 验证命令

```bash
# 在 ui/ 下
pnpm test                 # vitest run
pnpm exec tsc --noEmit    # 类型检查
pnpm lint
pnpm build                # 涉及构建配置或路由时必跑
```
