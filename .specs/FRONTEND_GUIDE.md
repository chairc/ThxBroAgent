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
- `SUPER_ADMIN_ONLY_ROUTES` 是**路由级**名单（同一动作码可能同时覆盖可委派与超管专属路由）。当前包含：高敏平台配置（`system-settings` 读写、`email-config` 写 / 测试、`identity-providers` 全部、`POST /app-config/auth`）、平台治理（平台角色授予、用户注销处置、用户 A2A 权限、组织创建 / 删除）、服务所有权转移（Bot / 用户服务转移）。MCP / A2A 服务配置、资产总览、孤儿资产与孤儿技能归档已按模块写码委派，不再列入该名单。
- 平台角色 CRUD（`POST /admin/roles`、`PUT|DELETE /admin/roles/{role_id}`）按 `admin.roles.write` 生效，非超管写入权限码必须是自己平台有效权限码的子集；`super_admin` 角色只读；平台 / 组织角色端点作用域隔离；平台角色授予 `PUT /admin/users/{user_id}/roles` 仍为超管专属。
- 目标保护：`_check_super_admin_protection` 阻止修改超管账户的角色 / 状态 / 密码与删除；非超管不可查看超管会话。高敏配置（品牌 / 导航 / 登录方式 / SMTP / 身份源写）保持超管专属，`admin.settings.read/write` 当前仅委派 Agent 通用配置；模型供应商与桌面版本管理分别使用 `admin.model.read/write`、`admin.releases.read/write`。
- 新增 / 修改路由必须同步：策略表条目（或豁免理由）、`super_admin_only` 判定、服务层不变量与权限子集校验、策略覆盖 / 执行器测试，并在 §3.3.1 / §3.3.2 补充对应权限码的矩阵说明。

### 3.3 页面与动作码矩阵（现行）

| 页面 / 分区 | 页面入口码 | 读取动作码 | 写入 / 管理动作码 | 边界与依赖说明 |
| --- | --- | --- | --- | --- |
| 用户管理（平台） | `page.admin.users` | `admin.users.read` | `admin.users.write` | 超管账户不可改角色 / 状态 / 密码 / 删除；非超管不可看超管会话；角色名依赖 `admin.roles.read`；MCP 密钥弹窗 `asset.mcp.read/write`；A2A 权限、待注销处置、平台角色授予超管专属 |
| 角色管理（平台） | `page.admin.roles` | `admin.roles.read`；平台角色权限目录 `admin.permissions.read`；组织角色权限目录 `admin.permissions.org.read`（平台视图，不要求组织成员关系） | `admin.roles.write` | 权限矩阵按角色作用域过滤：平台角色仅 `admin.*` / `page.admin.*` / `asset.*` / `billing.plan.manage`，组织角色仅 `org.*` / `page.organization.*` / `asset.*`；组织角色权限目录走 `GET /admin/permissions/organization`，组织模式（`/organization` 上下文）仍按 `org.read`；非超管只能授予自身拥有的平台码；`super_admin` 角色只读；平台角色授予以超管专属；平台控制台切到组织角色时角色列表按 `admin.roles.read`，写操作仍按 `org.role.manage` |
| 权限管理（平台） | `page.admin.permissions` | `admin.permissions.read` | `admin.roles.write`（分配角色权限） | “分配权限”还需 `admin.roles.read` 加载角色列表，弹窗权限矩阵按平台 / 组织角色作用域过滤；组织模式使用 `org.read` / `org.role.manage` |
| 组织管理（平台） | `page.admin.organizations` | 列表 `admin.organizations.read`；详情 / 成员 / 用户 / 角色 `org.read` / `org.user.read`，平台管理员只读查看仍需 `admin.organizations.read` | 创建 / 删除 `admin.users.write`（超管专属）；成员与组织角色通过组织端点 `org.member.invite` / `org.member.remove` / `org.user.write` / `org.role.manage` | 无 `admin.organizations.read` 时前端不请求列表并提示无权限；平台管理员默认只读；写操作保持超管专属或组织成员权限；订阅变更走平台码 `billing.plan.manage` |
| 资产总览 | `page.admin.assets` | `GET /admin/assets/overview` → `admin.asset.overview.read` | — | 接口已移出超管专属名单，按码委派；无读码提示无权限且不请求；页面码默认仅超管持有，可由平台角色配置 |
| 孤儿资产 | `page.admin.orphans` | `GET /admin/assets/orphans` → `admin.asset.orphans.read` | `POST /admin/assets/orphans/skills/archive` → `admin.asset.orphans.write` | 读写接口均按码委派、不在超管专属名单；无读码不请求，无写码隐藏归档入口并提示只读 |
| 服务管理 | `page.admin.services` | MCP `admin.mcp.read`；A2A `admin.a2a.read`；服务使用情况 `admin.server.overview.read` | MCP `admin.mcp.write`；A2A `admin.a2a.write`（含用户服务启停按服务类型分别校验） | 服务管理子标签按各自读码过滤；`/admin/mcp-servers`、`/admin/a2a-servers` 与 `/app-config/*` 配置路由按对应写码判定，创建 / 编辑 / 删除不再超管专属；无写码只读隐藏写入口；服务所有权转移仍为超管专属（`admin.users.write`） |
| 技能管理 | `page.admin.skills` | `admin.skill.read`（列表 / 详情 / 版本 / 导入报告 / 使用统计） | `admin.skill.write`（编辑、发布、启停、回滚） | 无读码不请求并提示；无写码只读隐藏开关与编辑入口；审核队列走内容审核码 |
| 内容治理 | `page.admin.content` | `admin.content.governance.read`（记忆 / 个人技能总览） | `admin.content.governance.write`（归档） | 原 `admin.content.write` 已重命名为 `admin.content.governance.write`（迁移 0021 同步角色映射）；无读码不请求，无写码只读隐藏归档入口 |
| 内容审核 | `page.admin.reviews` | `admin.content.review.read`（审核队列） | `admin.content.review.write`（通过 / 拒绝） | 无读码不请求并提示；无写码只读隐藏通过 / 拒绝入口 |
| Bot 管理 | `page.admin.bots` | `admin.bot.read`（列表 / 详情 / 版本 / ACL 只读；`GET /bots/shadow-diff` 同码） | `admin.bot.write`（创建、发布版本、启停、ACL 授权；Bot 转移为超管专属仍用该码） | 无读码不请求并提示；无写码只读隐藏创建 / 版本 / 启停 / ACL 入口；业务 Bot API 保持 owner / ACL + 管理员治理边界：`manage` 不包含 `use`，管理员对他人 Bot 仅可停用 / 归档 |
| 模型接入 | `page.admin.model` | `admin.model.read` | `admin.model.write` | 全部 `/app-config/models*` 可委派（迁移 0022 从 `admin.settings.*` 拆出） |
| 工具包 | `page.admin.toolpacks` | `admin.tools.read` | —（当前只读） | `/admin/tool-packs`、`/admin/tool-loading`；无读码提示无权限且不请求 |
| 桌面发布 | `page.admin.releases` | `admin.releases.read` | `admin.releases.write` | `/admin/desktop-releases`（迁移 0022 从 `admin.settings.*` 拆出） |
| 云盘配额 | `page.admin.drivequota` | `admin.drive.read` | `admin.drive.write` | 受资料库开关控制显示；全局默认配额与单用户配额使用同一组码；不再依赖超管专属 `system-settings` |
| 通用配置 | `page.admin.config` | Agent 标签 `admin.settings.read` | Agent 标签 `admin.settings.write` | 品牌 / 导航 / 登录方式 / SMTP / 身份源仍为超管专属（前端保留 `isSuperAdmin` 分支） |
| 平台授权审计（无独立页面） | —（当前无前端页面码 / 导航入口） | `admin.audit.read` | —（只读） | 仅对应 `GET /api/admin/authz-audit`：按时间倒序分页查询平台作用域授权变更事件，支持 `action` / `actor_user_id` / `target_user_id` / `from` / `to` 筛选，`page/page_size` 上限 200；平台作用域按码判定、超管直通；组织审计另走 `org.audit.read` |
| 订阅计划（用户中心附加） | 无页面码；超管或持 `billing.plan.manage` + `subscription_plan` 开关 | `billing.plan.manage` | `billing.plan.manage`（计划更新、用户订阅分配/取消、组织订阅） | 计划 / 订阅接口（含 `DELETE /admin/users/{user_id}/subscription` 取消用户套餐）均按平台码 `billing.plan.manage` 判定，不在超管专属名单；平台角色可配置该码；仅超管或持码平台管理员可见；超级管理员与平台管理员全局豁免套餐计划约束（积分预检/扣减/摘要与有效权益预览统一生效） |
| 组织控制台（独立 `/organization`） | `page.organization.overview` / `members` / `roles` / `permissions` / `audit` | `org.read` / `org.user.read` 等 | `org.write` / `org.member.invite` / `org.member.remove` / `org.user.write` / `org.role.manage` / `org.audit.read` | 仅组织 owner / admin 使用，请求 `/organization/**`，不得包含平台码 |

> 前端三态门控现状：用户管理、角色 / 权限面板、组织管理、通用配置 Agent、模型目录、桌面发布、云盘配额、资产总览、孤儿资产、服务管理（MCP / A2A / 服务使用情况）、技能管理、内容治理、内容审核、工具包、Bot 管理均已按“无读码不请求并提示 / 只读隐藏写入口 / 读写可操作”实现。

#### 3.3.1 新增 / 变更动作码矩阵（迁移 0021 / 0022）

> 下列权限码均为平台作用面（`surface=admin`、`category=admin`），仅平台角色可配置，组织角色不可配置；迁移 [0021adminmodulepermissions](../api/alembic/versions/0021adminmodulepermissions_admin_module_permissions.py) 与 [0022modelreleasepermissions](../api/alembic/versions/0022modelreleasepermissions_model_release_permissions.py) 写入权限目录、迁移平台角色旧码映射并补齐平台内置 `admin` / `super_admin` 默认授权。平台管理员无对应读码时前端不发起请求并提示无权限；仅有读码时隐藏写入口并提示只读。

| 权限码 | 所属模块 / 页面码 | 动作类型 | 对应接口（`ROUTE_POLICIES`） | 前端门控与行为 | 委派 / 边界说明 |
| --- | --- | --- | --- | --- | --- |
| `admin.organizations.read` | 用户管理-组织管理 / `page.admin.organizations` | 查看 | `GET /admin/organizations`；平台管理员查看 `GET /admin/organizations/{org_id}`、`/members`、`/users`、`/roles` 时通过 `platform_admin_code` 同码校验 | `UserOrganizationPanel` 无读码提示无权限且不请求列表；平台管理员只读展示列表/详情/成员，写入口隐藏 | 平台码可配置；组织成员仍按 `org.read` / `org.user.read` + active 成员关系；组织创建 / 删除仍为 `admin.users.write` 超管专属；订阅变更走 `billing.plan.manage` |
| `admin.skill.read` | 技能管理 / `page.admin.skills` | 查看 | `GET /admin/skills`、`/usage-stats`、`/catalog/usage-stats`、`/import-report`、`/{skill_id}/versions`、`/{skill_id}/versions/{version_id}`、`/{name}/content` | `SkillManagement` 无读码提示无权限且不请求列表/统计/版本；只读可查看详情与版本 | 平台码可配置；系统技能业务数据仍受所有者 / 技能作用域规则约束；公开审核另走 `admin.content.review.*` |
| `admin.skill.write` | 技能管理 / `page.admin.skills` | 编辑 / 管理 | `POST /admin/skills/{skill_id}/publish`、`/{name}/content`、`/{name}/enable`、`/{name}/disable`；前端编辑/启停/回滚走技能业务接口并先校验本码 | 无写码只读隐藏启停开关、编辑、发布、回滚入口并提示只读 | 平台码可配置；`asset.skill.*` 保留给组织业务能力，不再作为管理模块策略码 |
| `admin.bot.read` | Bot 管理 / `page.admin.bots` | 查看 | `GET /bots/shadow-diff`（管理端路由）；Bot 业务读接口保持 owner / ACL 可见性校验 | `BotManagement` 无读码不请求列表与运行时默认值并提示无权限；只读可看列表/详情/版本/ACL（仅 `can_manage` 可读 ACL） | 平台码可配置；业务 Bot API 不属于 admin 路由策略，仍由 owner / ACL + 后端 `can_manage` / `can_admin_operate` 判定 |
| `admin.bot.write` | Bot 管理 / `page.admin.bots` | 编辑 / 管理 | `POST /admin/bots/{bot_id}/transfer`（仍为超管专属）；创建、版本发布、启停、ACL 授权由业务 Bot API 在 owner / ACL / 管理员治理边界下执行 | 无写码只读隐藏创建、新建/编辑/发布版本、启停、ACL 授权入口；写操作前校验本码 | 平台码可配置；ACL `manage` 不包含 `use`；管理员对他人 Bot 仅可停用 / 归档（不可启用或改配置） |
| `admin.mcp.read` | 能力接入-服务管理-MCP / `page.admin.services` | 查看 | `GET /admin/mcp-servers`、`/health`、`/{server_name}/tools`；`GET /app-config/mcp-servers` | 服务管理按读码过滤子标签；无 `admin.mcp.read` 不显示 MCP 标签、不请求 MCP 列表/健康/工具 | 平台码可配置；工具包读取独立使用 `admin.tools.read` |
| `admin.mcp.write` | 能力接入-服务管理-MCP / `page.admin.services` | 编辑 / 管理 | `POST/PUT/DELETE /admin/mcp-servers*`、`PUT /admin/mcp-servers/{server_name}/enabled`；`POST /app-config/mcp-servers*`；`POST /admin/user-services/mcp-servers/{server_id}/enabled` | 无写码只读隐藏新增/编辑/删除/类别切换并禁用启停开关，提示只读 | 已移出 `SUPER_ADMIN_ONLY_ROUTES`，可由平台管理员持码委派；用户服务所有权转移仍超管专属 |
| `admin.a2a.read` | 能力接入-服务管理-A2A / `page.admin.services` | 查看 | `GET /admin/a2a-servers`；`GET /app-config/a2a-servers` | 服务管理按读码过滤子标签；无 `admin.a2a.read` 不显示 A2A 标签、不请求 A2A 列表 | 平台码可配置 |
| `admin.a2a.write` | 能力接入-服务管理-A2A / `page.admin.services` | 编辑 / 管理 | `POST/PUT/DELETE /admin/a2a-servers*`、`PUT /admin/a2a-servers/{a2a_id}/enabled`；`POST /app-config/a2a-servers*`；`POST /admin/user-services/a2a-servers/{server_id}/enabled` | 无写码只读隐藏新增/编辑/删除/类别切换并禁用启停开关，提示只读 | 已移出 `SUPER_ADMIN_ONLY_ROUTES`，可由平台管理员持码委派；用户服务所有权转移仍超管专属 |
| `admin.server.overview.read` | 能力接入-服务管理-服务使用情况 / `page.admin.services` | 查看 | `GET /admin/user-services/usage` | `UserServiceUsage` 无读码提示无权限且不请求；服务管理按该码过滤“服务使用情况”标签 | 平台码可配置；用户自建 MCP / A2A 启停分别按 `admin.mcp.write` / `admin.a2a.write` 校验 |
| `admin.tools.read` | 能力接入-工具包 / `page.admin.toolpacks` | 查看 | `GET /admin/tool-packs`、`GET /admin/tool-loading` | `ToolPackManagement` 无读码提示无权限且不请求 | 平台码可配置；当前模块只读，无写码 |
| `admin.content.governance.read` | 内容管理-内容治理 / `page.admin.content` | 查看 | `GET /admin/content/memories`、`GET /admin/content/skills` | `ContentGovernance` 无读码提示无权限且不请求记忆/技能总览 | 平台码可配置；跨用户治理视角只读展示 |
| `admin.content.governance.write` | 内容管理-内容治理 / `page.admin.content` | 编辑 / 处置 | `POST /admin/content/memories/{memory_id}/archive`、`POST /admin/content/skills/{skill_id}/archive` | 无写码只读隐藏归档按钮并提示只读 | 由原 `admin.content.write` 重命名；迁移 0021 将平台角色旧码映射到本码并退役旧码 |
| `admin.content.review.read` | 内容管理-内容审核 / `page.admin.reviews` | 查看 | `GET /admin/skills/reviews` | `SkillReviewQueue` 无读码提示无权限且不请求审核队列 | 平台码可配置；审核队列属于内容审核模块，不再复用 `asset.skill.read` |
| `admin.content.review.write` | 内容管理-内容审核 / `page.admin.reviews` | 编辑 / 审核 | `POST /admin/skills/reviews/{skill_id}/approve`、`POST /admin/skills/reviews/{skill_id}/reject` | 无写码只读隐藏通过 / 驳回按钮并提示只读 | 平台码可配置；不再复用 `asset.skill.write` |
| `admin.asset.overview.read` | 资产总览 / `page.admin.assets` | 查看 | `GET /admin/assets/overview` | `AssetOverview` 无读码提示无权限且不请求资产汇总/属主明细 | 按命名规范为资产总览新增；已移出 `SUPER_ADMIN_ONLY_ROUTES`；页面码默认仅超管持有、可由平台角色配置 |
| `admin.asset.orphans.read` | 孤儿资产 / `page.admin.orphans` | 查看 | `GET /admin/assets/orphans` | `OrphanAssets` 无读码提示无权限且不请求孤儿资产报告 | 按命名规范为孤儿资产新增；已移出 `SUPER_ADMIN_ONLY_ROUTES`；页面码默认仅超管持有、可由平台角色配置 |
| `admin.asset.orphans.write` | 孤儿资产 / `page.admin.orphans` | 编辑 / 处置 | `POST /admin/assets/orphans/skills/archive` | 无写码只读隐藏“归档孤儿技能”入口并提示只读 | 按命名规范为孤儿资产新增；已移出 `SUPER_ADMIN_ONLY_ROUTES` |
| `admin.model.read` | 能力接入-模型供应商 / `page.admin.model` | 查看 | `GET /app-config/models`、`/classification`、`/usage`、`/audit` | `ModelCatalogAdmin` 无读码提示无权限且不请求模型目录 / 分类 / 用量 / 审计；只读可查看配置与用量 | 迁移 0022 从 `admin.settings.read` 拆出；平台角色旧码映射补齐；个人模型路由 `/app-config/my-models*` 仍为登录豁免 |
| `admin.model.write` | 能力接入-模型供应商 / `page.admin.model` | 编辑 / 管理 | `POST /app-config/models`；`PUT\|DELETE /app-config/models/classification`；`PUT\|DELETE /app-config/models/{model_id}`；`POST /app-config/models/{model_id}/enabled`、`/default`、`/probe`、`POST /app-config/models/test` | 无写码只读隐藏新增 / 编辑 / 删除 / 启停 / 默认 / 巡检 / 测试入口并提示只读 | 迁移 0022 从 `admin.settings.write` 拆出；可委派、不在超管专属名单 |
| `admin.releases.read` | 平台设置-版本管理 / `page.admin.releases` | 查看 | `GET /admin/desktop-releases` | `DesktopReleaseManager` 无读码提示无权限且不请求发布记录；只读可查看发布历史 | 迁移 0022 从 `admin.settings.read` 拆出；平台角色旧码映射补齐 |
| `admin.releases.write` | 平台设置-版本管理 / `page.admin.releases` | 编辑 / 管理 | `POST /admin/desktop-releases`、`DELETE /admin/desktop-releases/{release_id}` | 无写码只读隐藏上传 / 发布与删除入口并提示只读 | 迁移 0022 从 `admin.settings.write` 拆出；可委派、不在超管专属名单 |

#### 3.3.2 其他新增 / 委派权限与存量核查

| 权限码 | 模块 / 页面码 | 动作类型 | 对应接口 | 前端门控与边界 |
| --- | --- | --- | --- | --- |
| `admin.permissions.org.read` | 角色管理-组织角色权限视图 / `page.admin.roles` | 查看 | `GET /admin/permissions/organization` | 平台角色可配置；组织角色不可配置；无码时角色管理不请求组织角色权限目录并提示无权限；组织模式（`/organization`）仍走 `org.read`；不要求组织成员关系 |
| `billing.plan.manage` | 订阅计划（用户中心附加，无页面码；受 `subscription_plan` 开关保护） | 管理 | `GET /admin/plans`、`PUT /admin/plans/{plan_key}`、`PUT /admin/users/{user_id}/subscription`、`PUT /admin/organizations/{org_id}/subscription` | 平台角色可配置；超管或持码平台管理员显示计划分区，可编辑计划权益并分配用户 / 组织订阅；不在 `SUPER_ADMIN_ONLY_ROUTES`；`org.plan.manage` 为组织侧预留码（当前无路由消费） |
| `admin.audit.read` | 平台授权审计（当前无独立页面码 / 导航入口） | 查看（只读） | `GET /admin/authz-audit` | 存量权限核查：仅对应平台授权审计查询接口（只读分页、时间倒序；支持 `action` / `actor_user_id` / `target_user_id` / `from` / `to` 筛选，`page/page_size` 上限 200）；平台作用域按码判定、超管直通；无写操作；组织审计另走 `org.audit.read` 与 `page.organization.audit` |

#### 3.3.3 前台业务页面资产权限矩阵（迁移 0023）

> 下列权限码均为业务作用面（`surface=business`、`category=asset`），平台角色与组织角色均可配置。按 **方案 A** 仅用于前台 UI 门控，不登记 `ROUTE_POLICIES`；业务接口仍由登录态 + owner / ACL + 服务层不变量校验，前端隐藏不构成安全边界（遗留项见 `202612-asset-frontend-permissions` 规格）。

| 权限码 | 前台入口 / 组件 | 读码行为（无读码） | 写码行为（仅读码） |
| --- | --- | --- | --- |
| `asset.task.read` / `asset.task.write` | 左侧导航任务区、`/` 新建任务、`/sessions/[id]`、`SessionsProvider` | 不请求会话列表与 SSE，不挂载详情，隐藏任务入口与任务列表并提示无权限 | 隐藏新建任务/新建会话入口；首页输入禁用并提示只读；会话详情复用 `readOnly` 只读态 |
| `asset.task.overview.read` | `/tasks` → `TaskLedgerView` | 不订阅 `useTaskLedger`（零请求）并提示无权限 | 本页只读，无写码 |
| `asset.automation.read` / `asset.automation.write` | `/automation` → `TaskManagementPanel` 及定时任务/执行历史/任务模板/例程子视图 | 不挂载子视图（零请求）并提示无权限 | 隐藏新建、启停、触发、编辑、删除入口并提示只读 |
| `asset.library.knowledge.read` / `asset.library.knowledge.write` | `/knowledge`、`/library` 知识库标签 → `KnowledgeManager` + `DocumentDetailView`；任务对话 `ChatInput` 知识库挂载入口与新建任务页预选 | 不请求知识库/文档列表并提示无权限；对话内不展示知识库入口且不请求知识库列表 | 隐藏新建、编辑设置、启停、删除、导入文档、文档删除与分块/向量写入口；对话内禁用挂载复选项并隐藏「恢复全部启用知识库」 |
| `asset.library.drive.read` / `asset.library.drive.write` | `/library` 文件库标签 → `DriveManager` + `DrivePreview` | 不请求目录/配额并提示无权限 | 隐藏上传、新建文件夹/文件、编辑、删除、共享、收藏、Agent 授权；保留查看/搜索/下载/加入对话 |
| `asset.skill.read` / `asset.skill.write` | `/skills` → `SkillManager`；任务对话 `ChatInput` 技能入口与 `SessionDetailView` 技能提炼 | 不请求技能列表并提示无权限；对话内不展示技能入口且不请求技能列表 | 隐藏新建、上传技能包、安装/卸载、收藏、编辑、删除、提交审核、回滚；对话内技能列表只读不可选择、隐藏提炼入口且发送不携带 `skillIds` |
| `asset.bot.read` / `asset.bot.write` | `/bots` → Bot 群聊页 + `BotInboundPanel` | 不请求 Bot 列表并提示无权限 | 隐藏/禁用群聊选择与创建；隐藏入站凭证签发与撤销 |
| `asset.mcp.read` / `asset.mcp.write`、`asset.a2a.read` / `asset.a2a.write` | `/services` → `MyServices`（按标签分别门控） | 无读码标签不展示且不请求对应列表；均无读码提示无权限 | 无写码标签隐藏新建、启停、编辑、删除并提示只读 |

**作用域规则**：平台内置 `user` 角色勾选的 `asset.*` 码是组织端前台资产权限的「可配置项 + 生效上限」——平台取消勾选后组织角色权限目录不展示该码，历史勾选也不生效；用户处于组织作用域时 `asset.*` 权限 = 组织角色授予 ∩ 平台 `user` 角色 asset 码（仅组织端勾选且不超平台上限才生效）；未选中有效组织（未加入/退出组织）时恢复平台级权限（实现见 `access_resolver.resolve_scoped_permission_codes` 与 `resolve_platform_user_permission_codes`）。组织端无独立启用开关，通过组织角色勾选决定；非 asset 码保持原平台/组织合并规则。公开外链 `/drive/public/[token]` 不挂权限码。`asset.library` 仅作为命名分段，不设无消费点的父码；`asset.bot.write` 由迁移 0023 重新引入。

**路由访问控制**：布局层 `FrontendRouteGuard` 通过 `@/lib/access/frontend-route-access` 的路径 → 读码规则表统一校验当前路径，缺码时不挂载页面子节点并提示无权限（覆盖直接 URL、前进后退与快捷键）；左侧导航入口与导航快捷键按同一组读码显隐/拦截；页面组件内门控保留为二次防护。`/admin`、`/organization` 仍由 `AuthGuard` 单独守卫，`/drive/public/[token]` 等公共页不在规则表内。

### 3.4 前端门控规则

- 统一使用 `useAuth().can(code, orgId?)`；单动作按钮可用 `PermissionGate code="..."` 包裹。`super_admin` 的 `can()` 恒真，无需再写 `isSuperAdmin || ...` 冗余分支。
- **三态标准**：
  1. 无读码：不发起对应读取请求，渲染明确的“无权限”提示（如 `admin.*.noReadPermission`），不得依赖后端 403 兜底或 shadow 放行来展示数据。
  2. 仅有读码：渲染数据，禁用输入、隐藏保存 / 删除 / 重算等写入口，并显示只读提示（如 `*.readonlyHint`）。
  3. 读 + 写码：允许提交，服务端仍按同一动作码校验，前端隐藏不构成安全边界。
- 页面入口只判断 `page.admin.*` / `page.organization.*` 与功能开关；读取码、写入码与附属目录码分层判断。典型依赖：角色页平台角色权限目录需 `admin.permissions.read`、组织角色权限目录需 `admin.permissions.org.read`、权限面板分配需 `admin.roles.write` + `admin.roles.read`、用户详情平台角色列表需 `admin.roles.read`。
- 角色权限矩阵必须按角色作用域过滤：平台角色只展示 `admin.*` / `page.admin.*` / `asset.*` / `billing.plan.manage`，组织角色只展示 `org.*` / `page.organization.*` / `asset.*`；不得让平台角色展示组织面权限或反之。后端同规则校验（`is_platform_role_configurable_code` / `is_organization_configurable_code`），组织权限目录接口只返回组织可配置码。
- 身份布尔仅用于**超管专属路由 / 既有服务层不变量**：如待注销处置、A2A 权限、平台角色授予、组织创建删除、服务所有权转移、高敏配置分区，以及平台管理员 MCP 仅密钥模式与 Bot 管理员治理边界。不得用 `isPlatformAdmin` / `isSuperAdmin` 隐藏或放行本应由 `admin.*.write` / `billing.plan.manage` 控制的可委派操作（MCP / A2A 服务配置、资产总览 / 孤儿资产已按模块码委派）。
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

> 权限码：Agent 配置（`/app-config/agent`）为 `admin.settings.read/write`；模型目录（`/app-config/models*`）为 `admin.model.read/write`；桌面版本管理（`/admin/desktop-releases*`）为 `admin.releases.read/write`；MCP / A2A 服务配置为 `admin.mcp.read/write`、`admin.a2a.read/write`；通用配置中的品牌 / 导航 / 登录 / SMTP / 身份源写路由仍按 `SUPER_ADMIN_ONLY_ROUTES` 超管专属，详见 §3.3。

### 用户与组织（组织 / RBAC / 订阅计划）

> 接口鉴权以 RBAC 路由策略为准（页面码 / 动作码与前端门控见 §3）；下表为前端已消费接口快照。组织与 RBAC 接口受 `GET /app-config/features.org_rbac` 门控，计划接口受 `subscription_plan` 门控；开关关闭时接口返回 404。

| 方法   | 路径                                                    | 说明                       | 权限码 / 准入 |
| ---- | ----------------------------------------------------- | ------------------------ | --------- |
| GET  | `/admin/organizations`                                | 组织列表（分页 + 关键词 + 状态）      | `admin.organizations.read`（platform） |
| POST | `/admin/organizations`                                | 新建组织（自动加入属主并授予 owner）    | `admin.users.write`；超管专属 |
| PUT  | `/admin/organizations/{org_id}`                       | 改名 / 归档 / 转移属主           | `org.write`（organization，需成员关系） |
| GET  | `/admin/organizations/{org_id}/members`               | 成员列表（含组织内角色）             | `org.read`（organization）；平台管理员只读跨组织查看仍需 `admin.organizations.read` |
| POST | `/admin/organizations/{org_id}/members`               | 添加成员并授予组织内角色             | `org.member.invite` |
| DELETE | `/admin/organizations/{org_id}/members/{user_id}`   | 移除成员（同时撤销组织内角色）         | `org.member.remove` |
| GET  | `/admin/permissions`                                  | 权限码目录（只读，按分类分组）          | `admin.permissions.read` |
| GET  | `/admin/permissions/organization`                     | 组织角色可配置权限目录（平台作用域只读，供角色管理查看组织角色权限） | `admin.permissions.org.read` |
| GET  | `/admin/roles?org_id=`                                | 角色列表（空 org_id 返回系统模板）    | `admin.roles.read`（platform） |
| POST | `/admin/roles`                                        | 新建平台角色（组织角色走 `/organization/**`） | `admin.roles.write`；非超管受自身权限子集限制 |
| PUT  | `/admin/roles/{role_id}`                              | 更新角色（权限码全量覆盖；`super_admin` 角色只读） | `admin.roles.write`；非超管受自身权限子集限制 |
| DELETE | `/admin/roles/{role_id}`                            | 删除自定义角色（系统角色 / 占用中拒绝） | `admin.roles.write` |
| PUT  | `/admin/users/{user_id}/roles`                        | 覆盖用户在指定作用域内的角色授予        | `admin.roles.write`；超管专属 |
| GET  | `/admin/users/{user_id}/effective-access?org_id=`     | 有效权限 + 有效权益（只读预览，不参与鉴权） | `admin.users.read` |
| GET  | `/admin/plans`                                        | 计划列表 + 权益矩阵              | `billing.plan.manage`（平台码，超管直通） |
| PUT  | `/admin/plans/{plan_key}`                             | 更新计划与权益（值必须是标量）         | `billing.plan.manage`（平台码，超管直通） |
| PUT  | `/admin/users/{user_id}/subscription`                 | 分配用户订阅                   | `billing.plan.manage`（平台码，超管直通） |
| DELETE | `/admin/users/{user_id}/subscription`               | 取消用户当前生效套餐（事务内同步状态/有效期/周期额度/审计） | `billing.plan.manage`（平台码，超管直通） |
| PUT  | `/admin/organizations/{org_id}/subscription`          | 分配组织订阅（解析时优先于用户订阅）      | `billing.plan.manage`（平台码，超管直通） |
| GET  | `/admin/authz-audit`                                  | 平台授权审计事件（只读分页 / 筛选；无独立前端页面） | `admin.audit.read`（平台码，超管直通） |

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
