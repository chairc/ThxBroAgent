# identity

用户账号、OIDC 单点登录、第三方账号登录、注销与到期清理、MCP 服务级令牌

> 目录形态：能力型（无门面）｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
oidc/
    __init__.py
    service.py
third_party/
    __init__.py
    service.py
registration/
    __init__.py
    service.py
deletion/
    __init__.py
    service.py
    cleanup.py
token/
    __init__.py
    service.py
user/
    __init__.py
    service.py
preferences/
    __init__.py
    service.py
access/
    __init__.py
    service.py
authz_audit_service.py
authz_snapshot_service.py
```

## 模块与入口

- `oidc/`：OIDC 单点登录
- `third_party/`：第三方账号登录、注册策略门控、首次登录联系方式补验证、绑定与解绑（state 一次性消费、建号策略、解绑保护）
- `registration/`：邮箱验证码注册、verified contact 事务化建号与邮箱密码登录；验证码摘要按用途隔离，供第三方补验证与注销复用
- `deletion/`：自助注销（影响预览、再验证、冻结、恢复）与到期物理清理 worker
- `token/`：MCP 服务级令牌
- `user/`：用户账号与认证
- `preferences/`：用户个性化偏好（ThxBro 回复语气与人设的读写用例）
- `access/`：登录后访问摘要（平台/组织权限码、组织列表、当前组织切换）
- `authz_audit_service.py`：授权审计写入（与业务同事务、best-effort / 强制两档）与按作用域查询
- `authz_snapshot_service.py`：作用域权限码解析（cache-aside），组织作用域解析时传入平台内置 `user` 角色权限码作为 `asset.*` 上限；`AUTHZ_REDIS_CACHE_ENABLED=on` 时读版本化快照，未命中回源并写入，Redis 异常自动回源；按 `cache` / `database` 来源上报解析计数

## 依赖

- 跨业务域：`errors`
- 领域层：是
- 基础设施：无
- 核心配置：是

## 使用方

`app/application/admin/services/access_admin_service.py`、`app/application/admin/services/organization_admin_service.py`、`app/application/automation/events/mcp_subscriber.py`、`app/bootstrap/wiring/agents.py`、`app/bootstrap/wiring/identity.py`、`app/interfaces/http/authz/enforcer.py`、`app/interfaces/http/admin/authz_audit_routes.py`、`app/interfaces/http/identity/auth_routes.py`、`app/interfaces/http/identity/account_deletion_routes.py`、`app/interfaces/http/admin/admin_deletion_routes.py`、`app/interfaces/http/identity/third_party_routes.py`、`app/interfaces/http/user_settings/assistant_style_routes.py`、`tests/app/application/identity/test_authz_audit.py`、`tests/app/application/identity/test_authz_cache.py`、`tests/app/application/identity/test_mcp_service_token_service.py`、`tests/app/application/identity/test_oidc_login_service.py`、`tests/app/application/identity/test_third_party_login_service.py`、`tests/app/application/identity/test_account_deletion_service.py`、`tests/app/application/identity/test_account_cleanup_service.py`、`tests/app/application/identity/test_user_sso_mapping.py`、`tests/app/application/identity/test_assistant_style_service.py`

## 扩展指引

- 各能力子包主类即对外契约；只有出现跨能力编排时才引入 `service.py` 门面，不要新增只做转发的门面。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
