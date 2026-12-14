# HTTP 端点测试

覆盖公开与管理员 HTTP 端点契约的测试，包括注册默认关闭等行为。

## 覆盖范围

| 文件 | 覆盖点 |
| --- | --- |
| `test_admin_org_rbac_feature_off.py` | 订阅计划开关默认关闭与守卫 404、接口注册、功能开关快照字段 |
| `test_permission_policy_coverage.py` | 权限策略表覆盖：受守卫路由必有策略、无孤儿条目、公开路由无策略、重复键与 `/api` 前缀归一 |
| `test_permission_enforcer_modes.py` | 鉴权执行依赖：off/shadow/on、超管直通、组织作用域与成员校验、404 策略与 503 fail-closed |
| `test_admin_platform_scope.py` | 平台作用域权限码与平台管理员可访问范围 |
| `test_session_read_permissions.py` | 会话跨用户只读角色矩阵（超管/平台管理员/普通用户）、写接口不放行、属主查询失败拒绝与 VNC 握手前归属校验 |
| `test_library_feature_off.py` | 资料库开关关闭态与路由保留 |
| 其余 `test_*_routes.py` | 对应模块端点契约 |

