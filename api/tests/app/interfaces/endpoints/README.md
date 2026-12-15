# HTTP 端点测试

覆盖公开与管理员 HTTP 端点契约的测试，包括注册渠道、权限边界与功能开关关闭态。

## 覆盖范围

| 文件 | 覆盖点 |
| --- | --- |
| `test_admin_org_rbac_feature_off.py` | 订阅计划开关默认开启与关闭守卫 404、组织/RBAC 管理接口注册、功能开关快照字段 |
| `test_permission_policy_coverage.py` | 权限策略表覆盖：受守卫路由必有策略、无孤儿条目、公开路由无策略、重复键与 `/api` 前缀归一 |
| `test_permission_enforcer_modes.py` | 鉴权执行依赖：默认 on / shadow 观测、超管直通、平台管理员只读组织、组织作用域与成员校验、404 策略与 503 fail-closed、管理前缀默认拒绝与不可委派路由 |
| `test_permission_boundary.py` | 权限边界与退役码收口：RBAC 只覆盖管理端路由，业务对象仍走 ACL / 归属校验 |
| `test_admin_platform_scope.py` | 平台作用域权限码与平台管理员可访问范围 |
| `test_organization_console_routes.py` | 组织控制台路由契约、候选搜索精确匹配参数透传与组织作用域策略覆盖 |
| `test_drive_admin_routes.py` | 管理端资料库配额路由：默认配额读写、单用户配额与重算 |
| `test_registration_methods.py` | 公开注册能力查询接口契约 |
| `test_admin_auth_config.py` | 注册渠道启用前通知能力校验 |
| `test_session_read_permissions.py` | 会话跨用户只读角色矩阵（超管/平台管理员/普通用户）、写接口不放行、属主查询失败拒绝与 VNC 握手前归属校验 |
| `test_library_feature_off.py` | 资料库开关关闭态与路由保留 |
| 其余 `test_*_routes.py` | 对应模块端点契约（账户注销、助手风格、SSO、资料库、第三方登录、用户模型等） |

