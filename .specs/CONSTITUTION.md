# 项目开发约束（Constitution）

> 适用对象：参与本仓库开发的人与 AI。
> 优先级：本文件 > 功能规格 `spec.md` > 既有开发指南 > 个人习惯。冲突时按此顺序裁决。
> 违反任一条款即视为"未完成"，无论功能是否跑通。

---

## 0. 项目事实（用于判断改动的影响面）

| 层 | 位置 | 技术栈 | 约束要点 |
|---|---|---|---|
| 后端 | `api/` | Python 3.12 / FastAPI / SQLAlchemy 2 async / Pydantic v2 / Alembic | 四层 Clean Architecture，依赖单向 |
| 前端 | `ui/` | Next.js 16 App Router / React 19 / TS 5 strict / Tailwind 4 / shadcn+Radix | 服务端组件优先，命名导出 |
| 桌面端 | `desktop/app`（Electron）、`desktop/connector`（Python） | Electron 33 / PyInstaller | 壳与连接器解耦，打包产物不入库 |
| 沙箱 | `docker/sandbox/` | Python 3.10 / FastAPI / Playwright / VNC | 会话级隔离，禁止跨会话共享状态 |
| 多模态 | `mcp-multimodal/` | Python 3.12 / Playwright / GLM | 作为独立 MCP 服务 |
| 编排 | `docker/` | Compose / Nginx / PgBouncer / SearXNG | 配置变更要能在生产 compose 复现 |

后端分层（`api/app/`）：`interfaces`（HTTP/SSE 入口）→ `application`（用例编排）→ `domain`（业务与模型）← `infrastructure`（DB/Redis/外部服务）。
**依赖只能向内**：`domain` 不得 import `interfaces`/`application`；`interfaces` 不写业务逻辑。

**实现必须落在既有架构内**：新增或修改的代码只能放入既有分层与目录，跨层调用必须走既有端口（Protocol）、UoW、Service 与依赖注入。禁止在架构外新增平行目录、旁路实现或第二套同类逻辑；确需调整架构（新增层、改变依赖方向、替换核心机制）= L3，先出规格并评审。

---

## 1. 十三条硬约束

### C1 先规格后代码
L2 及以上改动（见 [README](./README.md) §4）必须先有 approved 的 `spec.md` 与 `tasks.md`，再动代码。
没有规格时，AI 只允许做调研和提问，不得直接改实现。

### C2 契约只增不改
- 后端统一响应体固定为 `{ code: number, msg: string, data: T | null }`。
- SSE 事件类型与字段：新字段必须可选、有默认值；禁止修改既有字段语义、禁止重命名、禁止删除。
- 前端解析必须对缺字段降级，不得因新字段缺失而抛错。
- 破坏性契约变更 = L3，必须单独规格 + 独立评审 + 版本化兼容期。

### C3 默认不动现状（开关纪律）
新功能默认 `off`（或与现状等价的默认值），通过环境变量 / 配置项 / 特性开关启用。
**关闭态必须有断言测试**：同一输入 → 与改动前一致的渲染 / 事件 / 响应体。
开关命名集中在 `api/app/core/features.py`（后端）与只读接口 `GET /api/app-config/features`（前端读取，需登录）。

### C4 零迁移优先
能用 `events` JSON、`sessions.memories` JSONB、配置项、Redis 解决的，不新增数据表、不改列。
确需迁移时：单一 head、幂等、提供 `downgrade`，并在规格里写明回滚步骤。

### C5 测试是验收证据
- 新逻辑必须有单测；修 bug 必须先有能复现的测试。
- 契约相关改动必须有"开关开 / 开关关"两组断言。
- 提示词变更必须同步英文，并通过 `prompts.registry.manifest` 哈希门禁与中英一致性测试（见 §2.1）。
- 不允许通过删除、跳过（`skip`）、放宽断言来"让测试通过"。

### C6 一单元一提交
一个 `tasks.md` 单元 = 一个 commit。提交粒度必须可独立回退。
Git 提交信息必须全英文，包括 subject、body 和 footer；不得包含中文说明。代码符号、路径、标识符等专有内容可按原样保留。
提交信息统一使用 Conventional Commits 格式：`<type>(<scope>): <English summary>`。`scope` 必填，使用简短的小写模块名、功能名或影响范围，例如 `feat(ui): add session search`、`fix(login): handle expired tokens`、`i18n(prompts): sync English prompt assets`。

允许的 `type`：

| Type | 用途 |
|---|---|
| `feat` | 新增用户可见或系统能力 |
| `fix` | 修复错误行为 |
| `i18n` | 国际化与本地化资产或逻辑变更 |
| `refactor` | 不改变外部行为的代码重构 |
| `perf` | 性能改进 |
| `test` | 仅测试相关变更 |
| `docs` | 文档变更 |
| `build` | 构建系统或依赖配置变更 |
| `ci` | 持续集成配置变更 |
| `chore` | 不属于以上类别的维护工作 |
| `revert` | 撤销既有提交 |

若提交包含不止一类改动，按主要目的选择一个 type；scope 描述本次单元的主要影响范围。summary 使用英文祈使语气，首字母小写，不加句号；需要补充说明时，body/footer 也必须使用英文。
禁止把无关改动混入同一提交（格式化、重命名、顺手优化）。

### C7 安全不倒退
- 新增接口默认要求登录（`Depends(get_current_user)`），除非规格明确写明为公开接口及理由。
- 响应体不得包含密钥、内部路径、配额上限、他人数据。
- 新增写接口必须校验归属与权限；Bot / 技能 / 文件路径不得越权。
- 前端不得把密钥、token、内部地址写进客户端可读配置。

### C8 真实证据
声明"完成"前必须给出：命令 + 输出（测试数字）、真实运行路径（HTTP/浏览器/日志）。
无法真实复现的场景，必须说明替代证据（单测 / 注入事件）并标注为"未实测"。
**禁止编造测试结果、提交哈希、日志输出。**

### C9 偏差必须回写
实现与规格不一致时，在 `spec.md` 的"偏差记录"里写清：原计划、实际做法、原因、影响面、后续是否补。
不得只解释在对话里。未收口项在 `tasks.md` 用 `- [ ] 遗留：...` 显式保留。

### C10 最小改动
只改与当前单元相关的文件。不重构无关代码、不升级无关依赖、不新增抽象层。
新增第三方依赖需在规格中说明必要性并获确认。

### C11 文档随代码同步
任何代码的新增、更新、修改、删除或重构，都必须同步更新受影响目录的 `README.md`：

- **新增目录**：必须新建 `README.md`，至少写清职责、目录内容、模块入口、依赖边界与验证方式；仅有 `__init__.py` 的聚合包也要说明职责与子包。
- **新增 / 重命名 / 删除文件**：更新所在目录 README 的目录结构与模块表。
- **调整职责、依赖方向或对外入口**：更新 README 对应段落，删除已失效描述。
- **一致性判据**：README 中列出的文件与入口必须真实存在，职责描述与当前实现一致。
- **例外**：不改变语义的纯格式化 / 注释错别字修正可不同步 README。

README 与代码不一致视为"未完成"，与测试失败同等处理。

### C12 无残留（改完即清）
代码新增、修改、删除或重构完成后，必须检查并清除因本次改动而失效的残留，不留死代码：

- 未被引用的函数、方法、类、模块、导出、变量、常量、类型与接口定义。
- 不再使用的参数、关键字参数、导入、配置项、环境变量读取与数据字段。
- 逻辑迁移后失效的分支、被注释掉的旧实现、临时调试代码与废弃注释。

判据：在受影响范围（含前端、桌面端、沙箱、测试与脚本）内检索确认零引用；确需保留必须在 `spec.md` 的偏差记录中写明理由。
只清理本次改动造成的残留；与本单元无关的历史死代码属独立单元，不得顺手删除（见 C6、C10）。

### C13 许可文件头

所有**源码与脚本文件**必须携带 Apache 2.0 许可声明文件头：

- 覆盖类型：`.py`、`.ts`、`.tsx`、`.js`、`.mjs`、`.cjs`、`.sh`、`.ps1`、`.css`、`.html`。
- 文本采用 [LICENSE](../LICENSE) 附录样板，署名统一为 `Copyright 2026 ThxBro Contributors`，不随提交年份滚动更新。
- 插入位置不得破坏语法：shebang（`#!`）与 PEP 263 编码行（`# -*- coding: ... -*-`）保持在前两行，头注释紧随其后；hashbang 只能位于文件第 1 行，`'use client'` 等指令、CSS `@import`、HTML `<!DOCTYPE>` 之前只允许合法注释。
- 不要求：JSON（无注释语法）、Markdown、YAML/TOML/INI 等配置文件，以及第三方引入代码（`.venv`、`node_modules` 天然排除）。
- **`api/skills/` 只读排除**：该目录为第三方/内置技能包源，禁止修改（含补写许可文件头），见 §2。
- 新增文件必须自带文件头；存量文件已于 2026-12 由 `chore(license)` 单元统一补齐，无需重复处理。

---

## 2. 后端约束（`api/`）

- 应用层目录结构遵循 [APPLICATION_LAYOUT.md](./APPLICATION_LAYOUT.md)：`application/<业务域>/` 为"门面 + 共享基座 + 能力子包"，新增业务文件不得落在包根白名单之外。
- 基础设施层目录与适配器拆分遵循 [INFRASTRUCTURE_LAYOUT.md](./INFRASTRUCTURE_LAYOUT.md)：端口由内层定义、具体实现留在 `infrastructure/`，由组合根装配；禁止向 `application/`、`interfaces/` 反向依赖。
- Python 注释与 docstring 统一 **Google Style**：模块头说明文件用途，不写作者/时间；公共函数/类写摘要，并按需补 `Args` / `Returns` / `Raises`；标题行与 `Args` / `Returns` 描述行末尾不加句号。
- 函数必须标注参数与返回类型；业务异常用自定义异常类，禁止裸抛 `Exception`。
- 日志统一 `logging.getLogger(__name__)`；关键分支（失败、降级、回退）必须可观测。
- 禁止硬编码业务名 / 用户 ID / 环境地址，走配置。
- 工具（`domain/services/tools/`）新增必须：继承基类、有单测、有失败路径、注册到工具包且默认不影响全量注入。
- **`api/skills/` 目录只读（禁止修改）**：该目录为第三方/内置技能包源，仅作技能迁移/回退源（运行时事实源为数据库）；禁止新增、修改、删除、重命名、格式化或批量补写许可文件头该目录下任何文件，任何提交不得包含 `api/skills/` 的改动。确需更新技能包必须由外部来源整体替换并经用户明确确认。技能包本身必须自包含、可单独启用/停用。
- 长耗时或外部调用必须有超时与降级；不得无界重试。
- 面向用户的错误文案以**英文为源**，`zh-CN` 等译文写入 `core/i18n/locales/`；动态文案统一用 `localized(英文模板, **参数)`（见 `core/i18n/`）；禁止以文案文本驱动业务分支；代码注释不参与翻译。Agent 提示词、运行期文案与工具 schema 的语言规则见 §2.1。
- 热点文件（`agent_service.py`、`agents/core/agent_base.py`、`agents/orchestration/planner_react_flow.py`、`tools/mcp.py`）改动前必须先在规格里定位到函数与行号范围，禁止整文件重写。

## 2.1 国际化（i18n）约束

项目有三条独立但必须一致的 i18n 链路：接口/界面文案、Agent 提示词与回复语言、运行期文案与工具 schema。涉及任一链路的改动按 L2 处理，并在规格中写明语言矩阵与关闭态行为。

### 命名与语言码

- 语言资产（提示词、片段、运行期文案）统一使用语言码 `zh` / `en`：目录 `prompts/zh/`、`prompts/en/`，常量后缀 `_ZH` / `_EN`。禁止新增 `cn` 目录或 `_CN` 后缀。
- `cn` 只允许出现在 locale 值/别名中（`zh-CN`、`zh_CN`，如接口 i18n、Docker、系统 locale）。
- UI/接口 locale 使用 BCP 47：`en-US`（源）、`zh-CN`（译文）。

### 链路 A：接口与界面文案

- 后端面向用户的错误/提示文案：英文为源，译文放 `core/i18n/locales/`，动态文案统一 `localized(英文模板, **参数)`；HTTP/SSE 响应不得硬编码中文。
- 前端文案统一来自 `@/i18n` 字典：先写 `en-US` 源，再补 `zh-CN` 译文；禁止组件内新增中文字面量，提交前跑 `pnpm lint:i18n`。
- 禁止以文案文本驱动业务分支；错误分类看错误码（如 `ApiError.code`）。
- 不翻译：代码注释与日志、用户内容、Agent 产物、接口数据。

### 链路 B：Agent 提示词与回复语言

- 中文是唯一母版：`prompts/zh/` 与全部 `_ZH` 片段为源文本；英文包 `prompts/en/` 与 `_EN` 片段按中文逐段改写，不增删规则。
- 中文改动必须同提交同步英文，并执行 `python -m app.domain.agents.prompts.registry.manifest --sync` 刷新哈希基线；未同步时门禁失败。
- 按工作语言选择提示词包/片段；`REPLY_LANGUAGE_MODE=off` 时固定中文包、不注入语言块，输出必须与改造前逐字一致。该开关缺省 `on` 为 `features/202611-reply-language/spec.md` §10 已批准的例外，新增同类开关仍按 C3 默认 `off`。
- 机器契约标记（`[系统提示]`、`[执行面更新]`、`[附件技能提示: ]`、交付判据前缀等）保持中文原样，翻译即失效。
- 新增语种遵循 `features/202611-reply-language/spec.md` §11：默认英文包 + 语言块；专属包需登记 `PROMPT_PACKS` 与 manifest。

### 链路 C：运行期文案与工具 schema

- 语言来源分层：流程文案取 `plan.language`；会话链路取 `resolve_session_working_language(...)`；工具层取 `active_language()`。
- 新增用户可见的兜底/进度/错误文案必须同时提供中文母版与英文版本（`pick_localized` 或 `_ZH`/`_EN`），禁止只写中文；开关关闭或语言未判定时必须逐字中文。
- 工具 schema：`@tool` 中文描述为母版，英文写入 `tools/schema_i18n.TOOL_SCHEMA_EN`；新增/修改工具必须同步英文并由覆盖门禁测试校验；`get_tools(language)` 负责选择中英 schema。
- 与解析器强耦合的内部判定提示词就近维护 `_ZH`/`_EN`，按输入语言选择，不迁入 `fragments/`。
- 例外：MCP 工具描述由外部服务提供，不本地翻译；A2A `_INBOUND_SUGGESTIONS` 为外部机器契约保持中文；技能条目的 `description` 属目录数据，不翻译。

## 2.2 权限与授权（RBAC）约束

权限体系以既有 RBAC（`users.role` 身份 + 平台 / 组织角色 + 路由策略 + 页面码）为唯一授权门；页面、按钮与 API 的详细矩阵见 [FRONTEND_GUIDE.md](./FRONTEND_GUIDE.md) §3。

- **页面码只控入口**：`page.admin.*` / `page.organization.*` 仅控制前端导航、分区与布局可见性（叠加功能开关），不得替代接口动作码；每个 API 请求由全局执行器按路由策略独立校验动作码与作用域。
- **页面三态门控**：前端必须按“页面码进入 → 读码加载 → 写码操作”渲染。无读码时不发起读取请求并显示无权限提示；仅有读码时只读展示、禁用输入并隐藏写入口；读写码齐备才允许提交。`PERMISSION_ENFORCE_MODE=shadow` 只用于观测，不构成放宽前端门控的理由。
- **动作码与策略表**：管理端接口必须在 `api/app/interfaces/http/authz/policy.py` 的 `ROUTE_POLICIES` 登记动作码与作用域；`/admin/**`、`/app-config/**` 路由只能命中策略或 `ADMIN_PREFIX_EXEMPTIONS` 中的显式豁免。禁止新增 `require_admin` / `require_super_admin` 等身份守卫或绕过 `enforce_route_permission`。
- **不可委派路由**：无法按码委派的能力登记在 `SUPER_ADMIN_ONLY_ROUTES`（按路由而非按码，因同一动作码可能同时覆盖可委派与超管专属路由）；前端对应入口保留超管身份判断，不展示必然 403 的操作。可委派接口不得加入该名单。当前高敏配置（`system-settings` 读写、`email-config` 写/测试、`identity-providers` 全部、登录方式 `POST /app-config/auth`）仍为超管专属。
- **角色与授予边界**：`super_admin` 直通；`admin`（平台管理员）有效码 = 平台角色码 ∪ 平台级授予；`user`（普通用户）恒剔除 `page.admin.*` / `admin.*`（组织 owner/admin 亦不例外）。平台角色可配置码限定为 `admin.*` / `page.admin.*` / `asset.*` / `billing.plan.manage`，组织角色只能持有 `org.*` / `page.organization.*` / `asset.*` 且不得超过操作者组织权限子集；平台角色 CRUD 按 `admin.roles.write` 生效，非超管写入的权限码不得超出自身平台有效权限码；`super_admin` 角色只读；平台角色授予（`PUT /admin/users/{user_id}/roles`）保持超管专属。
- **服务层不变量不因 RBAC 放松**：超管账户受保护（非超管不可改其角色 / 状态 / 密码 / 删除，不可查看其会话）、对象归属与 ACL、组织 active 成员关系、订阅权益、平台 / 组织角色作用域隔离仍由服务层执行；动作码不得作为绕过这些检查的手段。
- **配置类动作码范围**：`admin.settings.read/write` 当前委派范围为 Agent 通用配置；模型供应商与桌面版本管理分别使用 `admin.model.read/write` 与 `admin.releases.read/write`；品牌 / 导航 / 登录方式 / SMTP / 身份源等高敏配置保持超管专属。
- **系统管理模块动作码**：各系统管理模块使用独立平台动作码：`admin.organizations.read`、`admin.skill.*`、`admin.bot.*`、`admin.mcp.*`、`admin.a2a.*`、`admin.server.overview.read`、`admin.tools.read`、`admin.model.*`、`admin.releases.*`、`admin.content.governance.*`、`admin.content.review.*`、`admin.asset.overview.read`、`admin.asset.orphans.*`；原 `admin.content.write` 由 `admin.content.governance.write` 替代。`admin.audit.read` 仅用于 `GET /api/admin/authz-audit` 平台授权审计只读查询，当前无独立前端页面。
- **变更同步**：新增或调整页面、动作码、路由策略与超管专属边界时，须同步更新权限目录 / 迁移与中英文案、`FRONTEND_GUIDE.md` §3 的页面矩阵、对应目录 README 与相关规格的偏差记录，并补齐策略覆盖、执行器与前端三态测试。

## 3. 前端约束（`ui/`）

- TypeScript `strict`；禁止 `any`（必要时 `unknown` + 收窄）；优先 `type` 而非 `interface`。
- 服务端组件优先，仅在需要交互时 `"use client"`。
- 组件文件 PascalCase / kebab-case 文件名为准（与现有 `components/chat/*.tsx` 保持一致），统一**命名导出**。
- UI 组件放 `@/components/ui/`，业务组件放 `@/components/`，纯函数放 `@/lib/`，Hooks 放 `@/hooks/`。
- 样式只用 Tailwind + `cn()`；颜色/间距走 CSS 变量，必须支持 `dark:`。
- 图标只用 `lucide-react`；组件只用 shadcn/Radix，缺什么装什么，不自造基础组件。
- 数据获取与 SSE 解析集中在 `@/lib/api/*`、`@/lib/session/session-events.ts`，组件内不直接拼 URL。
- 新增交互必须有可访问性：按钮有 `aria-label`，点击区域 ≥ 32px，键盘可达。
- 前端开关读取走 `use-ui-features`（模块级缓存、失败静默回落全 false，不 toast、不重试）。
- 用户可见文案（含 `toast`、`placeholder`、`aria-label`、`title`、按钮与空状态）必须来自 `@/i18n` 字典；`en-US` 为源模板，新增文案先写英文再补 `zh-CN` 译文；组件内不得新增中文字面量，提交前跑 `pnpm lint:i18n`。
- 权限准入遵循 §2.2 与 [FRONTEND_GUIDE.md](./FRONTEND_GUIDE.md) §3：页面码控入口，读码控加载，写码控操作；`isSuperAdmin` / `isPlatformAdmin` 只用于超管专属路由或既有身份不变量，不得用来替代可委派动作码。

技术栈版本、组件 / 样式 / 导入顺序细则与前端已消费的后端契约清单见 [FRONTEND_GUIDE.md](./FRONTEND_GUIDE.md)；与本节冲突时以本节为准。

## 4. 测试与门禁

| 改动面 | 必跑 |
|---|---|
| `api/` | `python -m pytest -q`（至少跑改动模块 + 关联模块） |
| `ui/` | `pnpm test`、`pnpm exec tsc --noEmit`、`pnpm lint:i18n`；涉及构建配置或路由时加 `pnpm build` |
| 提示词 / i18n 文案 | `python -m app.domain.agents.prompts.registry.manifest` 校验；`REPLY_LANGUAGE_MODE=on` / `off` 各跑全量；涉及前端文案时 `pnpm lint:i18n` |
| 契约 / SSE | 后端 payload 测试 + 前端解析测试 + 旧载荷兼容用例 |
| 迁移 | `alembic current` 与 head 一致，`upgrade`/`downgrade` 各验一次 |
| 桌面端 | `desktop/app` 构建 + 版本号 bump；涉及连接器时重打包并核对体积门禁 |

回归数字必须写进 `tasks.md` 收尾项，标注日期与 HEAD。

## 5. AI 协作行为约束

允许：读代码、写规格、按 `tasks.md` 实现、写测试、跑验证命令、更新文档。
禁止：

1. 未获规格批准就大面积改实现（L2+）。
2. 改动规格范围之外的文件（含"顺手"格式化、重命名、删注释）。
3. 伪造或转述未经执行的测试结果 / 构建结果。
4. 修改 `.env`、`api/config.yaml` 中的密钥；把真实密钥写入代码或文档。
5. `git push`、强推、`reset --hard`、删除分支等远端/破坏性操作。
6. 删除或跳过既有测试以通过门禁。
7. 在 `docs/` 下新建规格文件（该目录被 gitignore）；或在 `.specs/` 之外另建规格目录。规格统一放 `.specs/features/`。
8. 无确认地升级依赖、更换框架、引入新服务。
9. 在既有架构外新增平行目录、旁路实现或第二套同类逻辑；绕过端口 / UoW / Service 直连数据库或外部客户端。
10. 注释不符合 Google Style（含模块头写作者/时间、摘要与参数描述带句号）。
11. 改完代码未同步受影响目录 README，或新增目录未建 README（见 C11）。
12. 改动后遗留失效的函数 / 类 / 参数 / 导入 / 配置等残留未清理，也未在偏差记录中说明保留理由（见 C12）。
13. 新增源码文件缺少 Apache 2.0 许可文件头，或插入位置破坏 shebang / 指令注释位（见 C13）。
14. 修改 `api/skills/` 目录下任何文件（含新增、删除、格式化、重命名与批量补写许可头；见 §2）。
15. 直接向 `main` 分支 `git push`；`main` 为保护分支，改动须先提交到功能分支并通过 Pull Request 合入。

## 6. 完成的定义（DoD）

一个单元只有同时满足以下全部条件才算完成：

- [ ] `spec.md` 状态为 `verifying/done`，偏差已回写
- [ ] `tasks.md` 全部勾选，遗留项显式标注
- [ ] 新增/修改逻辑有测试，开关开/关两组断言齐备
- [ ] 全量回归通过，数字记录在案
- [ ] `tsc --noEmit` 无错误（涉及前端时）
- [ ] 契约、迁移、开关、权限四项自查通过（见 `templates/checklist.md`）
- [ ] i18n 自查通过（§2.1）：新增用户可见文案/提示词/工具 schema 已同步中英，命名符合 `zh`/`_ZH` 约定，关闭态断言与 manifest 门禁通过
- [ ] 注释符合 Google Style；新增代码全部落在既有架构与目录内，无平行实现
- [ ] 新增源码文件已携带 Apache 2.0 许可文件头（C13）
- [ ] 受影响目录的 README 已同步（新增目录已建 README），与代码结构一致
- [ ] 本次改动造成的失效代码已清理（无未引用的方法 / 类 / 参数 / 导入 / 配置），保留项已写明理由
- [ ] 已提交，提交哈希与信息记录在 `tasks.md`
