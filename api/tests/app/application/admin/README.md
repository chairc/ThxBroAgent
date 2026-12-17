# 管理端应用测试

覆盖管理端账号管理、配置、权限与资产操作的应用层测试。

## 覆盖范围

| 文件 | 覆盖点 |
| --- | --- |
| `test_user_admin_create_user.py` | 超管创建用户、密码哈希、联系方式校验、角色显示名取自平台角色表 |
| `test_user_admin_sessions.py` | 目标用户会话列表角色边界：平台管理员可列普通/管理员会话、不可列超管会话；超管可列任意会话；目标用户不存在返回 404 |
| `test_organization_access_services.py` | 组织创建/成员增删/属主保护、普通用户候选按用户名/手机号精确匹配与关键词模糊搜索、系统角色只读、角色占用与删除、有效访问（权限与权益分区）、组织订阅优先、平台角色分源与改名/禁删 |
| `test_identity_provider_admin_service.py` | 第三方登录平台配置 |
| `test_system_settings_locale.py` | 系统设置与语言覆盖 |
| `settings/` | 管理端设置服务测试，见 [settings/README.md](./settings/README.md) |

