# 权限框架架构分析与复杂度评估

> 分析对象：`api/app`（FastAPI + Clean Architecture）与 `ui/src`（Next.js 16）
> 基线：`main` / HEAD `220072c`（2026-12-14）
> 性质：静态架构分析；本次只更新本报告，不改代码或数据，也不执行测试。文中数量可由「附录 A：证据清单」复现。
> 定位：L0 调研产物；后续任何优化都属 L2/L3，须先按 `.specs/README.md` 写 `spec.md`。

---

## 0. 结论速览

| 问题 | 结论 |
|---|---|
| 现有框架是什么 | 自研 **RBAC + 作用域（platform / organization）+ 页面码**，数据落 6 张表，执行入口是全局依赖 `enforce_route_permission` + 126 条「方法 × 路径」策略表 |
| 是否够用 | 模型层面**够用且贴合**业务（多租户组织、管理端配置、页面 + 动作粒度）；工程层面是**半成品**：覆盖不全、双闸门并存、无缓存、无审计 |
| 五维复杂度 | 侵入性 3/5、学习成本 4/5、配置成本 3/5、维护成本 4/5、性能开销 3/5（单项越低越简单） |
| 是否替换成熟方案 | **不替换**。建议「保留 + 收敛」；按本报告权重的主观评分，现有方案 4.20/5，Casbin 3.70、Cerbos 3.25、OPA 3.20、SpiceDB 2.95、Keycloak 2.45 |
| 决策依据 | 当前更直接的问题是权限码消费点不清、双闸门、重复用户加载及审计缺口；替换引擎本身不会自动补上路由覆盖与资源归属校验 |

**一句话结论**：RBAC + 作用域的骨架符合现有平台/组织管理需求；优先治理权限码与真实消费点、显式分类路由、减少重复用户加载。换引擎不会自动消除旧身份守卫、资源归属校验或策略覆盖责任。

---

## 1. 现有权限框架的完整实现逻辑

### 1.1 分层与文件分布

| 层 | 位置 | 职责 |
|---|---|---|
| 领域模型 | `api/app/domain/identity/models/{user,role,permission,organization}.py` | `UserRole` 三级身份枚举、`Role`/`UserRoleGrant`/`UserRoleAssignment`、`Permission`、`Organization`/`OrganizationMember` |
| 领域纯函数 | `api/app/domain/identity/services/access_resolver.py` | 两个有效权限解析函数（预览口径 / 鉴权口径） |
| 仓储端口 | `api/app/domain/identity/repositories/access_control_repository.py` | 11 个方法：权限目录、角色 CRUD、授予、计数 |
| 应用服务 | `api/app/application/admin/services/access_admin_service.py`、`organization_admin_service.py`、`admin/base.py` | 角色 CRUD、授予、防提权子集校验、组织成员与角色编排 |
| 接口执行层 | `api/app/interfaces/http/authz/{policy,enforcer}.py`、`dependencies.py` | 策略表、全局鉴权依赖、旧身份守卫 |
| 基础设施 | `api/app/infrastructure/persistence/identity/**` | 6 张表 ORM + 仓储实现 |
| 迁移 | `api/alembic/versions/0010*、0011*、0012*、0013*、0014*` | 建表、平台角色、执行开关、解绑、权限系统 v2（5 个修订，共 1,002 行） |
| 前端 | `ui/src/providers/auth-provider.tsx`、`ui/src/components/admin/*` | `permissions`/`organizations` 上下文、`can(code, orgId?)`、菜单按页面码过滤 |

### 1.2 数据模型（6 张核心表）

```
users.role ──(枚举, 身份事实源)──> super_admin | admin | user
                                      │
roles(scope=platform, key=枚举值) ────┘   ← 平台角色的权限集合
roles(scope=organization, org_id=NULL)     ← 组织系统模板 owner/admin/member/reading_member
roles(org_id=<org>)                        ← 组织自定义角色
      │
      ├─ role_permissions(role_id, permission_code) ──> permissions(code, resource, action, category)
      │
      └─ user_roles(user_id, role_id, org_id?)  ← 授予唯一权威源；org_id 空=平台级
organizations / organization_members(status=active|suspended)  ← 成员关系闸门
```

关键事实：

- **平台身份仍是枚举**，不是外键（`users.role`），`roles.scope='platform'` 只是身份的可读影子记录；两者靠 `key == users.role.value` 字符串对齐（`enforcer.py:258-265`、`access_admin_service.py:94-99`）。改角色 key 会静默断链。
- **权限码 = `<resource>.<action>`**，另有 `page.admin.*` 页面码；权限不直接授予用户，只能进角色。
- **授予有作用域**：`org_id IS NULL` 为平台级，非空为组织内；同一用户在不同组织可有不同角色（`role.py:5-8`）。
- 迁移后权限码共 **50 个**（0010 种子 24 + 0012 新增 2 + 0014 新增 24），角色 7 个（平台 3 + 组织模板 4）。

### 1.3 请求级校验流程（真实执行链）

```
请求
 ├─ AuthMiddleware（interfaces/middleware/auth.py:115-174）
 │    JWT 校验 → Redis 黑名单 → 查 users（1 次）→ 冻结/auth_version → request.state.user_id
 ├─ 路由匹配
 ├─ enforce_route_permission（全局依赖；router.py:67）
 │    ├─ 无策略 → 放行（公开路由/业务路由）
 │    ├─ 模式 off → 放行（零查询）
 │    ├─ 先执行功能开关守卫（关闭态 404，避免泄露路由存在性；enforcer.py:147-168）
 │    ├─ 再查一次 users（第 2 次）
 │    ├─ super_admin → 直通
 │    ├─ 组织作用域：路径 org_id > 查询 org_id > X-Org-Id
 │    ├─ 组织策略校验 organization_members.active（1 次查询）
 │    └─ 查授予 + 平台角色（4 次查询：每个查询各带一次权限码映射查询）
 ├─ 端点依赖 require_admin / require_super_admin（存在时再查 users；不与 enforcer 的直接调用共享依赖缓存）
 └─ 端点业务逻辑（服务层再做归属 / 组织成员 / 防提权校验）
```

- **鉴权口径**用 `resolve_scoped_permission_codes`：平台作用域**不并入**组织内授予，避免「A 组织自定义角色放大平台接口」；组织作用域 = 平台码 + 目标组织码，忽略其他组织（`access_resolver.py:61-93`）。
- **预览口径**用 `resolve_effective_permission_codes`：不传组织时取「全部授予并集」，与管理端展示一致但与鉴权不一致（`access_admin_service.py:340-415`）。两个口径并存是有意设计，也是排障成本来源。
- **失败语义**：缺码 403、缺组织作用域 400、内部异常 503（fail-closed）、403 不回显所需码（`enforcer.py:87-257`）。
- **灰度**：`PERMISSION_ENFORCE_MODE=off|shadow|on`，代码缺省为 `on`（`core/features.py:411-429`），非法值回退 `off`；`shadow` 只记 would-deny 日志并按 `(user, method, path, code)` 去重（`enforcer.py:41-84`）。当前工作区 `.env` 与开发示例均设为 `shadow`，生产示例为 `on`；不能据此推断实际部署环境的运行模式。

### 1.4 角色 / 权限关联与防提权

| 机制 | 实现位置 | 规则 |
|---|---|---|
| 平台角色 | `roles.scope='platform'` | 内置 3 个不可删；`super_admin` 权限只读；自定义平台角色可 CRUD；只有超管能给用户授予平台角色 |
| 组织模板 | `roles(org_id IS NULL, scope='organization')` | owner/admin 只读（防锁死）；member/reading_member 可配权限；owner 只能通过「转移属主」产生 |
| 组织自定义角色 | `roles(org_id=<org>)` | 组织 owner/admin 可 CRUD，`key` 需匹配 `^[a-z][a-z0-9-]{1,63}$` |
| 防提权 | `admin/base.py:140-161` `ensure_permission_subset` | 非超管授予/配置的权限码必须是自身在该组织有效权限的子集 |
| 组织边界 | `admin/base.py:108-137` `require_organization_access` | 必须是 active 成员且命中 `org.*` 码；超管直通 |
| 静默保护 | `access_admin_service.py:283-287` | 仍被授予的角色不可删除 |
| 权限码合法性 | `access_admin_service.py:434-450` | 权限码必须存在于 `permissions` 目录，否则 400 |

### 1.5 四条并行的「权限」轴（重要）

项目里被叫作「权限」的其实是四套独立机制，互不复用：

| 轴 | 载体 | 判定点 | 与 RBAC 的关系 |
|---|---|---|---|
| 1. 动作/页面 RBAC | `permissions`/`roles`/`role_permissions`/`user_roles` | 全局依赖 + 策略表 | 本体 |
| 2. 平台服务授权 | `user_mcp_permissions`、`user_mcp_api_keys`、`user_a2a_permissions` | `permission_admin_service.py:130-187` 构建用户工具配置 | 并存，用同一「permission」命名空间，易混淆 |
| 3. 资源 ACL | `drive_entries/drive_shares/drive_share_links`；`bot_acl/session_bot_members` | `domain/drive/services/permissions.py`（owner > 直接共享 > 祖先继承）；管理端资料库路由另有 RBAC 策略 | 业务资源检查由服务/ACL 判定；管理端路由 RBAC 与 ACL 是两层 |
| 4. 订阅权益 | `plans`/`plan_entitlements` | `resolve_effective_plan` | 明确「计划不是角色」，不参与权限计算（`entitlement_resolver.py:1-40`） |

结论：**RBAC 主要覆盖管理端路由与页面；业务资源仍靠服务归属/ACL 判定**。部分管理路由（如资料库管理）同时使用 RBAC；`session.create`、`library.share`、`asset.bot.*` 等码的消费点不透明，应逐项盘点。

### 1.6 扩展点盘点

| 扩展点 | 位置 | 评价 |
|---|---|---|
| 路由策略表 | `authz/policy.py:65-203`（126 条） | 集中可审计，但**新增路由必须手工登记**，且仅对带旧守卫的路由有强制测试（`test_permission_policy_coverage.py:35-45`） |
| 全局依赖挂载 | `interfaces/http/router.py:67` | 一处挂载、端点无侵入；代价是无法按路由声明差异化策略 |
| 作用域解析 | `enforcer.py:124-144` | 路径 > 查询 > 请求头，已防 confused-deputy |
| 权限码目录 | `permissions` 表 + 迁移种子 | 新增码需写迁移，且没有「码 → 执行点」反向校验 |
| 有效权限纯函数 | `access_resolver.py` | 无 IO、可单测（9 个用例），是最干净的一层 |
| 功能开关 | `features.py`、`GET /app-config/features` | 支持 `off/shadow/on`；代码缺省为 `on`，但当前 `.env` 覆盖为 `shadow` |
| 前端闸门 | `auth-provider.tsx:392-414` `can()` | 有作用域参数；但页面入口仍由 `isAdmin`（身份枚举）决定，形成双事实源 |
| 菜单映射 | `admin-navigation.ts:110-124` `ADMIN_VIEW_PERMISSION_CODES` | 页面码与视图一一对应，但未与后端目录做一致性校验 |

---

## 2. 复杂度量化评估

### 2.1 五维打分

| 维度 | 分数（1 最简，5 最难） | 依据（可复现） |
|---|---|---|
| 代码侵入性 | **3** | 好处：全局依赖挂载，端点签名无需改（`router.py:67`）；成本：126 条策略需与路由同步、73 处 `require_admin`、39 处 `require_super_admin`、83 处 `get_current_user` 并存 |
| 学习成本 | **4** | 需同时理解：三级身份枚举 + 6 表 RBAC + 2 个 resolver + 2 种作用域 + 页面码/动作码 + 4 条授权轴 + 双闸门顺序（功能开关 → RBAC → 旧守卫 → 服务层） |
| 配置成本 | **3** | 有角色/权限管理 UI 可按分类多选；50 个码中 26 个出现在路由策略，13 个用于前端视图映射；余下码及页面子码存在消费不清/无执行点问题，配置者难判断「勾选是否真正生效」 |
| 维护成本 | **4** | 5 份权限迁移共 1,002 行、策略表与路由手工对齐、`users.role` 与 `roles.scope='platform'` 需要字符串对齐、预览与鉴权两套口径、无管理权限变更审计 |
| 性能开销 | **3** | 静态估算：认证 + RBAC 本身约 6 次（平台策略）或 7 次（组织策略）DB 查询；若端点再走 `require_admin`/`require_super_admin`，总数约 7/8 次。无权限缓存；没有生产延迟或 QPS 实测数据 |

**综合复杂度 3.4/5**（简单加权），属于「中等偏复杂，但复杂度集中在治理而非算法」。

### 2.2 规模量化

| 指标 | 数值 |
|---|---|
| 后端授权核心代码 | **2,714 行**（本报告列明的 14 个核心模型、解析器、仓储、策略、执行依赖与管理服务文件） |
| 前端授权相关代码 | 分布在 `auth-provider`、管理导航、角色/权限/用户管理面板；本轮未做全量 LOC 统计 |
| 授权相关测试 | 后端与前端均有权限解析、策略覆盖、模式及管理面板测试；本轮未执行测试 |
| 迁移 | 5 个授权相关修订，1,002 行 |
| 路由装饰器数 / 策略条目 | **311** / **126**（数量比为 40.5%；其中大量普通业务路由按设计走归属/ACL，不属于 RBAC 应覆盖面） |
| 权限码 | 50 个：26 个出现在路由策略，13 个被前端导航映射使用；其余 11 个的执行/展示语义需要逐项核验 |
| 数据表 | 6 张 RBAC/组织核心表；服务授权与 Drive/Bot ACL 另有各自的表与业务判定 |

### 2.3 关键缺陷（复杂度真正来源）

1. **权限码「可配但执行点不透明」**：`session.create/manage`、`library.share`、`asset.bot.write/publish`、`admin.organizations.read/write`、`admin.permissions.write` 不在路由策略表中；部分资源有自己的 ACL/归属校验，但不能据此证明这些 RBAC 码实际生效。`page.admin.roles|permissions|organizations` 在前端导航映射中未出现。先盘点全局消费者和部署中的角色授予，再决定隐藏/弃用/接线，避免误删自定义角色权限。
2. **覆盖测试的承诺被高估**：`test_permission_policy_coverage.py` 只断言「带 `require_admin/require_super_admin` 的路由必须有策略」，不检查业务路由，因此上述空档不会被 CI 拦住。
3. **双闸门残留**：平台路由仍是「RBAC + 旧身份守卫」；`require_super_admin` 路由上的 RBAC 码永远不会成为决定性因素（超管在 enforcer 直通），是冗余配置。
4. **重复加载**：enforcer 直接调用 `get_current_user`（`enforcer.py:188`），无法复用 FastAPI 依赖缓存。认证 middleware 已查一次用户；启用 RBAC 后 enforcer 再查一次；带 `require_admin`/`require_super_admin` 的路由还会通过 FastAPI 依赖加载一次（依赖内部缓存可复用其自身调用）。组织成员与访问仓储还会打开额外 UoW。
5. **身份与权限两套事实源**：前端入口 `canEnterAdmin = isAdmin || isOrgManager`（`app/layout-client.tsx:29`）用身份枚举；菜单可见性用权限码（`admin-navigation.ts:176-198`）。给平台身份为 `user` 的用户授予自定义平台角色和 `page.admin.*` 时，RBAC 层能算出许可，但旧 `require_admin` 仍会拒绝，前端入口也不可见；因此现有自定义平台角色并不能独立放宽旧身份边界。
6. **无缓存、无审计、无指标**：权限变更不写审计；`shadow` 只有日志去重，无 Prometheus 指标；权限缓存被 202612 规格显式列为非目标。

---

## 3. 适配性分析（业务场景 / 规模 / 粒度）

### 3.1 业务场景画像

| 维度 | 事实 | 对权限框架的含义 |
|---|---|---|
| 交付形态 | 可私有化部署，Compose 有 API、PostgreSQL/PgBouncer、Redis；部署文档支持 API 横向扩容 | 私有部署约束需要 PDP 可随包部署或本地运行；新增服务仍有运维成本，但并非架构上不可行 |
| 产品形态 | AI Agent 工作台：会话、项目、知识库、技能、Bot、A2A、资料库 | 大量「本人资源」判断，资源级 ACL 比通用策略引擎更贴合 |
| 租户模型 | `organizations` + `organization_members` + 组织角色；资产暂未做 `org_id` 归属隔离（202612 规格偏差 10） | 组织是「人-角色-权限」边界，不是资产边界；现在上 ReBAC 属超前 |
| 管理端流量 | 集中在管理员配置，非高频业务路径（202612 规格明确「管理端流量低」） | 权限判定可接受 DB 查询；缓存是优化而非必需 |
| 合规要求 | 代码中未发现独立、完整的授权决策审计链；本仓库无法据此判定部署方的法定合规要求 | 先补最小审计与路由覆盖；只有策略跨团队/跨服务独立治理成为要求时，OPA/Cerbos 的分离价值才明显 |

### 3.2 用户规模与并发

- 仓库没有生产用户数、组织数、权限检查 QPS 或 p95 延迟数据，不能把某个用户规模写成已验证事实。已批准的权限规格明确将管理端流量视为低频，并把缓存列为非目标，因此当前先不引入权限缓存。
- 部署说明支持将 API 服务横向扩到多个副本；这意味着进程内缓存不能自然保证副本间失效一致，若以后缓存应优先选共享版本号/Redis 或有明确失效机制的设计。
- 结论：7–8 次是代码路径推导的查询数，不是性能瓶颈结论。应先在真实部署记录 RBAC 路由的查询耗时、QPS、连接池等待和 p95，再决定是否缓存或引入 PDP。

### 3.3 粒度需求匹配度

| 需求 | 现状支持 | 匹配度 |
|---|---|---|
| 平台三级身份（超管/管理员/普通用户） | 枚举 + 平台角色 | 完全匹配 |
| 页面级访问控制（16 个管理页） | `page.admin.*` + 前端菜单 | 匹配（3 个页面码空转） |
| 动作级（读/写/发布/邀请/移除） | `resource.action`，`write` 覆盖增删改 | 匹配（发布、分享等码未接线） |
| 组织内自助管理 | 组织作用域 + 成员关系 + 防提权子集 | 匹配，是本框架最有价值的部分 |
| 资源级（文件共享、Bot ACL） | 独立 ACL 轴，非 RBAC | 匹配业务，但与 RBAC 未统一 |
| 按钮级细粒度 | 前端仅 11 处 `can()`；后端仅 read/write | 部分匹配；如需「创建/更新/删除」三分离，需扩码 + 扩策略 |
| 数据行级 / 属性级（ABAC） | 无 | 不匹配（当前无此需求） |

**适配性结论**：模型与已落地的管理业务**高度贴合**（4/5）；权限码消费与前后端闸门对齐**不足**（2.5/5）；建议先优化现有实现。这里的分数是架构评估，不是用户满意度或安全认证结论。

---

## 4. 主流方案对比

### 4.1 候选方案

| 代号 | 方案 | 模型 | 形态 |
|---|---|---|---|
| A | **现有自研 RBAC + 收敛** | RBAC0 + 作用域 + 页面码 | 进程内、同库 |
| B | **Casbin（PyCasbin）** | PERM / RBAC with domains / ABAC 函数 | Python 内嵌库；支持 `AsyncEnforcer`，可用适配器持久化策略 |
| C | **Cerbos** | YAML 策略 + RBAC/ABAC | 无状态 PDP 服务；另有本地 WASM/ePDP 形态 |
| D | **OPA / Rego** | 通用策略语言 | REST 常见为本机 daemon/sidecar；也可编译 WASM 后嵌入 |
| E | **SpiceDB（Zanzibar）** | ReBAC 关系图 | 独立有状态服务 |
| F | **Keycloak / 外部 IAM** | Realm Role / Client Role | 独立 IdP |

### 4.2 与本项目的匹配点 / 冲突点

| 方案 | 匹配点 | 冲突点 |
|---|---|---|
| **A 现有+收敛** | 已在四层架构内；复用 UoW / Protocol / i18n / 统一响应体；126 条策略与 50 个码已落库；前端 `can()` 与角色管理 UI 已成型；`off` 可回滚 | 双闸门、覆盖不全、无缓存/审计；策略表与路由手工同步 |
| **B Casbin** | `RBAC with domains` 可直接表达 `platform/org`，也支持 ABAC、角色继承与策略管理；异步 Python Enforcer 可接 async 应用 | 仍需设计模型与适配器，并决定现有 6 表是否保留为事实源；管理 UI 和路由策略表需对接；跨副本缓存/Watcher 与策略变更一致性要另行配置；额外依赖须按 C10 评审 |
| **C Cerbos** | 策略可独立测试、版本化；服务 PDP 适合多个后端共享；ePDP 可本地执行，避免必须走网络 | 应用仍要组装 principal/resource/context 属性；当前单体中策略仍须跟路由与业务动作对应；引入 YAML 策略治理、客户端集成和发布流水线；服务形态增加容器与健康/超时处理，ePDP 则增加 WASM 集成面 |
| **D OPA/Rego** | 表达能力强、可与多语言服务共享；支持 REST、WASM 等集成形态及 bundle 管理 | Rego 学习与策略治理成本高；应用需管理输入数据、bundle 更新与决策日志；当前大部分规则是角色码 + 作用域查表，表达力远超需求；sidecar 与 WASM 都仍需维护 PEP、策略测试和数据同步 |
| **E SpiceDB** | 组织成员、文件共享、Bot ACL 这类关系型判断适合 ReBAC；schema 可组合关系并统一检查 | 引入关系图 datastore 与关系同步；要处理授权数据一致性及 ZedToken；管理端「权限码配置」需映射到关系模型；当前组织还不是会话/文件/Bot 的资源归属边界，主要收益尚未出现 |
| **F Keycloak** | 可接 OIDC/SSO；realm/client role 适合身份、客户端和管理控制台授权，也有组织与部分细粒度管理权限 | 不是应用资源 ACL 的直接替代品；现有用户/组织/文件/Bot 权限仍需映射，认证用户与业务数据迁移影响面大；方案类别与授权库不完全相同 |

### 4.3 加权适配度评分（5 分制，权重为本项目主观定标）

权重：模型表达力 25%、架构契合 20%、迁移成本 20%、运维成本 15%、性能 10%、生态 10%（迁移/运维/性能维度分数越高代表越省）。评分是静态判断，建议按 ±0.5 分理解；官方文档确认的集成形态已纳入，未做性能基准。

| 方案 | 模型 | 架构 | 迁移 | 运维 | 性能 | 生态 | **加权分** |
|---|---|---|---|---|---|---|---|
| **A 现有 + 收敛** | 4 | 5 | 5 | 4 | 4 | 2 | **4.20** |
| B Casbin | 4 | 4 | 2 | 4 | 4 | 5 | 3.70 |
| D OPA | 5 | 2 | 1 | 3 | 4 | 5 | 3.20 |
| C Cerbos | 4 | 3 | 2 | 3 | 4 | 4 | 3.25 |
| E SpiceDB | 5 | 2 | 1 | 2 | 4 | 4 | 2.95 |
| F Keycloak | 2 | 2 | 1 | 3 | 4 | 5 | 2.45 |

> 评分是判断而非实测；Casbin/Cerbos/OPA 可采用进程内或 WASM 形态，因此不能把“必须新增独立 PDP 服务”作为它们的通用扣分项。排序反映本项目此刻的需求与迁移工作，不代表产品优劣。

### 4.4 迁移成本与收益

| 方案 | 迁移成本 | 必要迁移工作 | 预期收益 |
|---|---|---|---|
| **现有 + 收敛** | 低到中；沿用表、角色管理 UI 与权限码 | 核对 50 个权限码的语义；补全管理路由分类；合并用户/访问读取；补变更审计；不先引入缓存 | 提升权限配置可信度、减少重复 DB 往返、提升审计与路由漏配发现能力 |
| **Casbin** | 中；若保留现有表，无需先迁移数据；改用 `casbin_rule` 则成本升高 | 实现模型/适配器与现有角色/作用域映射；shadow 对比；处理跨副本缓存失效；适配管理 UI | 获得更成熟的 RBAC/ABAC/继承/deny 模型，便于未来复杂策略扩展 |
| **Cerbos / OPA** | 中到高；服务 PDP 会增加部署和调用链，本地 WASM 可降低服务运维但仍要改策略与集成 | 将策略迁到 YAML/Rego；实现 principal/resource/context 数据组装、PEP、bundle/版本发布、policy tests、fail-closed 和审计 | 策略生命周期独立治理；多个 API/语言共享策略；策略测试与版本回溯更清晰 |
| **SpiceDB** | 高；数据模型与资源关系需要迁移 | 定义关系 schema；导入/双写组织、文件、Bot 等关系；设计权限检查一致性与撤权；逐类切换 ACL | 统一表达跨组织、层级资源、分享继承等 ReBAC 场景，适合资产关系复杂化后使用 |
| **Keycloak** | 很高；这是身份与 IAM 迁移，不是单纯替换授权检查 | 迁移用户/凭据/身份映射、OIDC 客户端与角色；把组织和业务资源权限重新映射；安排兼容/回滚期 | 统一外部身份与 SSO 管理；对于现有自有用户和资源 ACL，直接授权收益有限 |

> 成本是基于当前代码结构的相对工程量，不是交付排期；具体日历时间取决于权限语义确认、私有化部署矩阵和数据迁移实况。生产角色授予状态未在本轮读取，清理成本需以部署数据为准。

---

## 5. 可落地的优化 / 重构方案

### 5.1 推荐方案 O1：保留框架，做「收敛」而非「重写」

按收益 / 成本排序给出 5 个候选工作包。均应先按 L2 规格拆分，保持 `{code,msg,data}` 契约。W1–W3 可先不新增表；W4 若仓库没有合适的持久审计模型，需在规格中说明新增审计表及回滚，不能把会话事件 JSON 当管理审计使用。

#### W1 权限码目录单一事实源（治理）

- 做法：建立明确的内置权限码清单，并将数据库目录视为运行时投影；历史 Alembic 修订保留各自冻结的数据快照。CI 增加三条校验：
  1. 策略表引用的码必须存在于目录；
  2. 每个页面码都必须对应前端视图，或注明是子面板/预留/弃用，不能留下无解释孤儿码；
  3. 每个码必须标记为路由策略、服务层/ACL、前端提示或预留；无法证明消费者的码进入人工复核清单。
- 改动面：清单与只读一致性校验、权限管理 UI 的说明/过滤策略、覆盖测试及 README；优先不改数据库结构。
- 收益：让管理员知道每个码实际控制的动作，防止策略、权限目录、前端页面映射继续漂移。
- 风险 / 回退：**先不要删除权限码或角色映射**。私有化部署可能有自定义角色授予；先导出/核对实际授予，再为弃用和清理单独写迁移规格。

#### W2 补齐执行点（把「可配」变成「可控」）

- 决策先行（建议写入规格）：
  - **业务资源**（会话、资料库、Bot）当前继续走归属 / ACL，不强行套全局 RBAC；对应 `session.*`、`library.share`、`asset.bot.*` 码先核对实现和已有角色授予，再决定隐藏、弃用或接线。
  - 若确实要按组织控制资产，应单独立「组织资产归属」规格（当前 202612 偏差 10 已承认缺失），而不是继续加空转码。
  - `admin.organizations.*`、`admin.permissions.write` 增加真实判定，或并入既有 `admin.roles.write` / `admin.users.write`。
- 做法（若选择接线）：优先复用现有全局路由策略或 application service 的权限端口，不再叠加第二套授权依赖；只有明确存在组织级资产授权需求时，才将资产归属及其策略纳入规格。
- 改动面：策略/依赖 5–8 处、服务层 3–5 处、测试 8–12 个。
- 收益：消除「勾了没用」的管理困惑；避免将资源级授权与页面/动作 RBAC 重复叠加。

#### W3 执行链收敛（性能 + 可维护性）

- 做法：
  1. **复用已加载用户**：让 middleware、enforcer 与 FastAPI 端点依赖读取同一个 request-scoped user/context，避免直接调用 `get_current_user` 再查一次。
  2. **收敛权限读取**：在同一 UoW 中用一次批量查询读取目标作用域的授予、角色及权限码，避免 repository 的逐段往返。
  3. **暂缓缓存**：规格明确管理端流量低；先采集查询耗时和 QPS。若测量证明需要缓存，再设计 Redis 版本失效、跨 API 副本一致性及撤权时效。
  4. **审查双闸门**：先逐路由记录旧身份守卫与新权限策略的职责；仅在新策略已保留旧语义且回归证据齐全后，逐批移除冗余守卫。
- 改动面：`middleware/auth.py`、`interfaces/http/dependencies.py`、`authz/enforcer.py`、访问控制仓储及对应 README/测试。
- 收益：减少重复 users 查询与权限数据往返；具体查询数和延迟收益应在实现前后按相同场景测量，不预先承诺降到某个固定数字。
- 风险 / 回退：`PERMISSION_ENFORCE_MODE=off` 只关闭路由策略依赖，不会关闭 application service 的 `require_organization_access` 或资源 ACL，不能视为整个权限系统的一键回退。

#### W4 安全与可观测性

- 审计：角色创建/更新/删除、授予/撤销、成员增删、权限码变更写入有主体、操作者、作用域、变更前后值和时间的持久审计记录；优先复用真正的审计模型，若不存在则经批准新增 append-only 表。
- 指标：立即记录 `permission_check_total{mode,result,reason}`、check latency、deny top-N；只有以后引入缓存时再记录 hit ratio。
- 测试：把「覆盖测试」从「带旧守卫的路由」升级为「所有 `/admin`、`/app-config` 路由必须命中策略或显式列入公开白名单」。
- 收益：可追溯、可灰度、可发现漏配；补齐 C7 的安全证据链。

#### W5 前端一致性

- 对齐前后端入口闸门：平台页面码可见性、`canEnterAdmin` 与旧 `require_admin` 的边界必须一起规格化；不能只改前端判断，否则会出现菜单可见但接口仍 403。
- 页面码映射与后端目录对齐（W1 的校验同时覆盖前端）。
- 把 `can()` 用到保存/删除等破坏性动作（当前 11 处），按钮级与接口级一致。
- 收益：消除「有权限无入口 / 有入口无权限」；组织管理员与自定义平台角色行为可预期。

### 5.2 备选方案 O2：引入 Casbin（仅当出现以下信号）

触发条件（任一）：出现角色继承 / 显式 deny / 条件策略（时间、IP、属性）；权限判定需要被多个服务复用；管理端出现按资源实例的动态授权需求。

- 实现路径：用现有 `roles/role_permissions/user_roles` 构造 Casbin policy snapshot，先 shadow 比对当前 resolver 与 Casbin 结果；若要采用 Casbin policy adapter，再决定是否迁移到 `casbin_rule`。PyCasbin 有 `AsyncEnforcer`，异步不是阻断因素。
- 迁移成本：新增依赖与评审、模型/匹配规则文件、适配现有角色和作用域、策略一致性/缓存失效设计、策略比对与回归；若保留现有表，可避免立即双写和数据迁移。
- 预期收益：后续需要角色继承、显式 deny、复杂 matcher 时更容易扩展；本项目当前规则简单，单换引擎不会自动补齐路由策略覆盖或审计。
- 回退：shadow 对比期切回当前 resolver；若另行迁移持久策略，保留可回滚的数据快照与 adapter 双读/双写期。

### 5.3 备选方案 O3：引入 Cerbos / OPA（仅当合规或服务化要求）

触发条件：需要「策略由安全团队独立维护 + 独立审计」，或后端拆分为多服务。

- 实现路径：先选定策略服务 PDP 或本地 WASM/ePDP，再实现 context assembler、fail-closed 行为、决策日志与 CI policy test。
- 迁移成本：策略模型重写、属性供给、Python PEP 集成、策略版本/分发、测试与私有化交付说明；服务形态还增加容器、网络/超时和健康检查，WASM 形态增加本地 runtime/SDK 集成。
- 收益：可将策略版本和决策治理从业务发布中拆出；代价仍包括应用侧策略调用点、资源属性同步及对现有权限 UI/DB 的整合。
- 回退：开关切回本地 enforcer。

### 5.4 不推荐

- **SpiceDB**：ReBAC 适合「资产共享图」，但本项目资产归属隔离尚未落地，先上关系图属超前建设。
- **Keycloak 替换身份**：本项目已有自有身份与 OIDC 接入；只有决定把账号生命周期/SSO 统一迁到 IdP 时才值得评估。它有 realm/client roles 和细粒度管理权限，但不自动迁移应用对象 ACL。

### 5.5 建议推进顺序

```
W1 目录治理 → W2 执行点补齐 → W3 执行链收敛 → W4 审计与指标 → W5 前端一致性
        （每个工作包一个 spec + tasks，独立提交、独立回退）
```

理由：W1 先让「配置面」与「执行面」对齐，否则 W2 接线会继续放大不一致；W3 依赖 W2 的语义稳定后再做缓存与合并闸门。

---

## 6. 最终结论

### 6.1 结论

**保留现有权限框架并做收敛优化（O1），不替换为 Casbin / Cerbos / OPA / SpiceDB / Keycloak。**

### 6.2 决策依据

1. **模型已匹配已落地的业务边界**：三级平台身份 + 组织成员/角色 + 页面/动作粒度，符合管理端；会话、文件、Bot 的组织级资产归属尚未落地，不能把这一缺口误判为引擎不足。
2. **替换无法修复真问题**：现有缺陷是覆盖不全、双闸门、重复查库、无审计；这些在任何外部引擎上**依然存在**，只是从自研代码搬到策略文件或外部服务。
3. **替换成本有差异但当前收益不足**：Casbin 支持 async，OPA/Cerbos 也不必然是独立服务；主要成本是策略模型、context 供给、部署/发布与现有角色 UI/存储的整合。SpiceDB 还需关系图数据同步。它们都不会自动分类未登记路由或补好业务对象归属。
4. **存量资产可复用**：126 条策略、50 个权限码、6 张核心表及角色管理 UI 已存在；当前 14 个核心授权文件约 2,714 行。替换可以复用部分资产，但仍需重新映射与逐项回归。
5. **开关只回滚路由执行层**：`PERMISSION_ENFORCE_MODE=off` 会关闭全局 route policy 依赖；application service 的组织权限和资源 ACL 仍然执行，需按具体路由确认回退语义。当前工作区 `.env` 为 `shadow`，生产示例为 `on`。
6. **先修治理风险更划算**：显式分类路由、核对权限码消费者、合并重复用户加载、补管理审计，都能独立交付并降低错配风险；性能缓存应等观测后再决定。

### 6.3 立即要做的 5 件事（按优先级）

1. 把 11 个消费语义不清的权限码逐项映射到策略、服务层、ACL 或 UI；核对部署中的角色授予后再决定隐藏/弃用，并补齐页面码映射决策（W1）。
2. 覆盖测试升级为「所有 `/admin`、`/app-config` 路由必须显式分类」（W4 的测试部分，可直接拦漏配）。
3. 复用请求级用户并合并访问仓储查询（W3 第一阶段，零缓存）；实现后以查询计数和 p95 对比确认收益。
4. 给角色/授予变更加审计（W4）。
5. 前端入口闸门与 `page.admin.*` 统一（W5）。

### 6.4 什么情况下应重新评估

- 实际部署观测显示组织/用户规模、权限 QPS 或 DB 连接池等待已令授权路径成为显著延迟/容量因素；
- 出现角色继承、显式 deny、条件策略（ABAC）等 RBAC0 无法表达的规则；
- 资产（会话/文件/Bot）做组织归属，且共享关系复杂到需要 ReBAC；
- 出现合规要求：策略必须由安全团队独立于业务代码维护与审计。

满足任一条件时，先用真实策略样本做概念验证，再按需要选择 Casbin（内嵌 RBAC/ABAC）、Cerbos/OPA（可服务化或本地执行）或 SpiceDB（关系图）。现有权限码与管理 UI 可作为迁移输入，但仍需适配。

---

## 附录 A：证据清单

```bash
# 端点 / 策略 / 守卫规模
grep -c '^    ("' api/app/interfaces/http/authz/policy.py                     # 126
grep -rhoE '@router\.(get|post|put|delete|patch)\(' api/app/interfaces/http | wc -l   # 311
grep -rho 'Depends(require_admin)' api/app/interfaces/http | wc -l            # 73
grep -rho 'Depends(require_super_admin)' api/app/interfaces/http | wc -l      # 39
grep -rho 'Depends(get_current_user)' api/app/interfaces/http | wc -l         # 83

# 权限码：50 个，后端强制 26 个（脚本见分析过程）
# 前端仅 11 处 can()（不含测试）
grep -rn "can(" ui/src --include=*.tsx --include=*.ts | grep -v "\.test\." | wc -l

# 授权相关迁移行数
wc -l api/alembic/versions/0010userorgrbac_user_org_rbac.py \
  api/alembic/versions/0011platformrole_platform_role.py \
  api/alembic/versions/0012permissionenforce_permission_enforce.py \
  api/alembic/versions/0013unbindplatform_unbind_platform.py \
  api/alembic/versions/0014permissionsystem_permission_system.py

# 本轮只做静态检查，没有执行测试
```

关键代码位置：

| 主题 | 位置 |
|---|---|
| 全局鉴权依赖挂载 | `api/app/interfaces/http/router.py:67` |
| 策略表 | `api/app/interfaces/http/authz/policy.py:65-203` |
| 执行依赖 | `api/app/interfaces/http/authz/enforcer.py:191-276` |
| 旧身份守卫 | `api/app/interfaces/http/dependencies.py:38-100` |
| 鉴权口径解析 | `api/app/domain/identity/services/access_resolver.py:61-93` |
| 防提权 / 组织闸门 | `api/app/application/admin/base.py:108-161` |
| 角色 CRUD 与授予 | `api/app/application/admin/services/access_admin_service.py:113-338` |
| 权限数据模型 | `api/app/infrastructure/persistence/identity/models/{permission,role}.py` |
| 认证中间件 | `api/app/interfaces/middleware/auth.py:115-174` |
| 执行开关（代码默认 on；当前 `.env` 为 shadow） | `api/app/core/features.py:411-429`、`.env:283` |
| 前端权限上下文 | `ui/src/providers/auth-provider.tsx:392-414` |
| 前端入口闸门 | `ui/src/app/layout-client.tsx:29` |
| 菜单权限映射 | `ui/src/components/admin/admin-navigation.ts:110-198` |
| 覆盖测试 | `api/tests/app/interfaces/endpoints/test_permission_policy_coverage.py:35-51` |
| 权限系统规格与偏差 | `.specs/features/202612-permission-system-v2/spec.md`、`.specs/features/202612-api-permission-enforcement/spec.md` |
| API 横向扩展 | `docker/README.md`（Compose 示例支持 `--scale api=3` / `api=5`） |

### 参考资料（官方文档）

- [Casbin RBAC with Domains](https://casbin.apache.org/docs/rbac-with-domains/)；[PyCasbin 官方仓库与 AsyncEnforcer](https://github.com/apache/casbin-pycasbin)
- [OPA 集成方式：REST、Go API 与 WebAssembly](https://www.openpolicyagent.org/docs/integration)；[OPA Bundles](https://www.openpolicyagent.org/docs/management-bundles)
- [Cerbos PDP 与组件概览](https://docs.cerbos.dev/cerbos/latest/index.html)；[Cerbos Hub 概念与 Embedded PDP](https://docs.cerbos.dev/cerbos-hub/concepts)
- [SpiceDB 建模与关系权限](https://authzed.com/docs/spicedb/modeling/developing-a-schema)；[SpiceDB 一致性与 ZedTokens](https://authzed.com/docs/spicedb/concepts/consistency)
- [Keycloak Server Administration Guide：Realm/Client Roles 与细粒度 Admin Permissions](https://www.keycloak.org/docs/latest/server_admin/)
