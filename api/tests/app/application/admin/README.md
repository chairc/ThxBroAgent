# 管理端应用测试

覆盖管理端账号管理、配置、权限与资产操作的应用层测试。

## 覆盖范围

| 文件 | 覆盖点 |
| --- | --- |
| `test_user_admin_create_user.py` | 超管创建用户、密码哈希、联系方式校验、角色显示名取自平台角色表 |
| `test_user_admin_list_plan_name.py` | 用户列表按 `plan_key` 批量解析计划名称 `plan_name`，无订阅为 `None` |
| `test_credit_service.py` | 积分链预检/扣减、免费模型豁免与每轮 token 明细、超管/平台管理员套餐豁免（无套餐放行、不扣减、摘要 `plan_exempt`）、用户/组织维度汇总、充值入账与套餐升级 |
| `test_subscription_admin_service.py` | 用户订阅取消：同一事务内订阅 canceled、有效期截止、周期额度过期与流水、审计事件（操作者/原套餐/结果）、无订阅 400、用户不存在 404、异常回滚不提交 |
| `test_user_admin_sessions.py` | 目标用户会话列表角色边界：平台管理员可列普通/管理员会话、不可列超管会话；超管可列任意会话；目标用户不存在返回 404 |
| `test_organization_access_services.py` | 组织创建/成员增删/属主保护、普通用户候选按用户名/手机号精确匹配与关键词模糊搜索、系统角色只读、角色占用与删除、有效访问（权限与权益分区，超管/平台管理员 `exempt` 标记）、组织订阅优先、平台角色分源与改名/禁删 |
| `test_identity_provider_admin_service.py` | 第三方登录平台配置 |
| `test_system_settings_locale.py` | 系统设置与语言覆盖 |
| `test_asset_disposition_i18n.py` | 删号资产处置方案（标签/动作/说明/阻断与建议）按请求语言渲染中英双版本 |
| `settings/` | 管理端设置服务测试，见 [settings/README.md](./settings/README.md) |

