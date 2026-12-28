# interfaces/http/admin

管理端路由：用户/组织与 RBAC/订阅计划/权限/内容治理/系统设置/应用配置/技能/资料库配额/授权审计。

## 目录结构

```text
admin/
├── __init__.py  # 包入口
├── access_routes.py  # 角色与权限路由：权限目录/角色 CRUD/用户角色授予/有效访问预览
├── admin_a2a_routes.py  # 管理端 A2A 服务配置：列表/增改删/启停（按分类派生鉴权）
├── admin_asset_routes.py  # 管理端用户服务用量/启停、所有权转移、资产总览与孤儿资产
├── admin_content_routes.py  # 管理端内容治理路由(M3): 用户记忆/技能跨用户总览与处置
├── admin_deletion_routes.py  # 待注销账户列表与恢复期撤销(超管)
├── admin_mcp_routes.py  # 管理端 MCP 服务配置：列表/健康快照/工具探测/增改删/启停
├── admin_permission_routes.py  # 管理端用户 MCP/A2A 权限分配（平台管理员仅密钥模式）
├── admin_routes.py  # 系统管理路由聚合门面（兼容再导出端点函数与 router）
├── admin_skill_routes.py  # 管理端系统技能路由(C4技能自服务): 列表/启停/在线编辑/效果回流统计
├── admin_tooling_routes.py  # 管理端工具包描述符与工具加载状态只读路由
├── admin_user_routes.py  # 管理端用户管理：CRUD/状态/资料/密码/资产影响/删除/会话列表
├── app_config_routes.py  # 应用配置管理路由（含登录注册策略、MCP/A2A 与模型目录）
├── authz_audit_routes.py  # 平台授权审计查询（admin.audit.read）
├── drive_admin_routes.py  # 系统管理-资料库配额：默认配额/用户用量配额/重算
├── email_config_routes.py  # SMTP 配置与超管已验证邮箱测试邮件
├── identity_provider_routes.py  # 第三方登录平台配置(超管)
├── organization_routes.py  # 组织管理路由：组织 CRUD 与成员增删
├── subscription_routes.py  # 订阅计划与套餐积分路由：计划 CRUD/启停、订阅分配、额度发放/调整/定价
└── system_settings_routes.py  # 系统设置路由
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `access_routes.py` | 平台角色/权限目录与组织作用域角色配置：目录读取按 `admin.roles.read` / `admin.permissions.read`，组织角色权限目录 `GET /admin/permissions/organization` 按 `admin.permissions.org.read`，角色 CRUD 按 `admin.roles.write`（非超管写入受自身权限子集限制，`super_admin` 角色只读）；平台角色授予仍超管专属；组织 owner/admin 通过 `/organizations/{org_id}/roles|permissions` 自助管理（内置角色名称只读、权限可配置） |
| `admin_content_routes.py` | 管理端内容治理路由(M3)：用户记忆/个人技能跨用户总览与处置，支持可选 `page`/`page_size`/`active_only` 后台分页与响应 `pagination`（不传分页参数保持原有返回）；读取按 `admin.content.governance.read`、归档按 `admin.content.governance.write` |
| `admin_deletion_routes.py` | 待注销账户脱敏列表与恢复期撤销；审计不记录目标联系方式。 |
| `admin_routes.py` | 系统管理路由聚合门面：按原顺序组合用户/MCP/A2A/权限/工具包/资产子路由，并兼容再导出全部端点函数与 `router` |
| `admin_user_routes.py` | 用户管理（`admin.users.read/write`）：CRUD/状态/资料/密码/资产影响/删除（含阻断影响面统一响应）/会话列表（超管目标对非超管屏蔽 403）；超管账户受保护 |
| `admin_mcp_routes.py` | MCP 服务配置（`admin.mcp.*`）：列表支持可选分页与搜索、健康快照（本副本口径）、工具懒加载探测（带管理员个人密钥）、增改删与启停；鉴权策略按分类派生（platform→user_api_key，system→none） |
| `admin_a2a_routes.py` | A2A 服务配置（`admin.a2a.*`）：列表支持可选分页与搜索、增改删与启停；更新仅提交部分鉴权字段时保留库中原凭证（`auth_provided`），非法策略返回 400 |
| `admin_permission_routes.py` | 用户 MCP/A2A 权限查看与全量覆盖设置；非超管仅可维护个人密钥（`keys_only`） |
| `admin_tooling_routes.py` | 工具包描述符与工具加载状态只读查询（`admin.tools.read`），优先运行时快照、无则按配置推导 |
| `admin_asset_routes.py` | 用户服务使用情况（`admin.server.overview.read`）与启停（按服务类型走 MCP/A2A 写码）、Bot/MCP/A2A 所有权转移、资产总览与孤儿资产治理（超管专属） |
| `admin_skill_routes.py` | 管理端系统技能路由(C4技能自服务)：列表 / 版本 / 正文 / 启停 / 发布按 `admin.skill.read` / `admin.skill.write`；公开技能审核队列按 `admin.content.review.read` / `admin.content.review.write` |
| `app_config_routes.py` | 应用配置管理路由，校验注册渠道通知能力已就绪后才允许启用；`/models*` 为模型目录 CRUD/用量/审计，按 `admin.model.read/write` 判定，模型列表与用量聚合支持可选 `page`/`page_size` 后台分页（模型列表附带全量口径 `unhealthy_count`），`/models/classification` 读写问题分类模型（fast 角色），`POST /models/{id}/probe` 立即巡检并回写健康状态；MCP / A2A 服务配置按 `admin.mcp.*` / `admin.a2a.*` |
| `authz_audit_routes.py` | 平台授权审计查询：`GET /admin/authz-audit` 只读分页、动作 / 操作者 / 目标用户 / 时间筛选；按平台码 `admin.audit.read` 判定（超管直通），当前无独立前端页面模块。 |
| `drive_admin_routes.py` | 资料库配额管理：按 `admin.drive.read/write` 判定（平台管理员与超管均可按码访问）；全局默认配额读写、用户用量/配额列表（支持可选 `page`/`page_size` 后台分页与响应 `pagination`，不传时保持 `limit` 兼容）、单用户配额设置与用量重算。 |
| `email_config_routes.py` | SMTP 配置读写与超管专用测试邮件路由，密钥不回显。 |
| `identity_provider_routes.py` | 第三方登录平台 CRUD/启停/删除保护/连通性测试（超管） |
| `organization_routes.py` | 平台组织目录与组织作用域接口：列表按 `admin.organizations.read`；创建/删除为超管专属（`admin.users.write`），组织订阅变更走平台码 `billing.plan.manage`；组织详情/成员/用户/角色按组织权限码由 owner/admin 管理，平台管理员跨组织只读查看仍需 `admin.organizations.read`；更新组织支持改标识/名称/描述与属主转移；候选用户查询支持 `search` 关键词与 `exact` 用户名/手机号精确匹配 |
| `subscription_routes.py` | 计划列表/新建/更新（含 `rank`、`scope`、`status` 启停）/删除（默认计划与存在订阅记录的计划不可删）、用户与组织订阅分配、用户订阅取消（`DELETE /admin/users/{user_id}/subscription`），以及额度发放/查询/调整、积分定价读写与用户/组织维度 token 用量查询（`/admin/credits/usage`）；均按平台码 `billing.plan.manage` 判定；计划与订阅端点受 `SUBSCRIPTION_PLAN_ENABLED` 保护，额度与定价端点受 `CREDITS_ADMIN_ENABLED` 保护（关闭时 404） |
| `system_settings_routes.py` | 系统设置路由 |

## 依赖与边界

- 只做协议转换：参数校验 → 调用 `application` 服务 → 统一响应；不写业务规则。
- 不得直接访问数据库或基础设施客户端；跨层能力经应用服务或 `bootstrap/wiring` 装配入口注入。
- 管理端接口统一受 [`authz/`](../authz/README.md) 的路由策略校验；平台作用域与组织作用域分别按权限码判定，组织路由额外校验 active 成员关系。
- 新增管理路由必须同步登记 `authz/policy.py`，否则覆盖测试失败。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/http/README.md](../README.md)
