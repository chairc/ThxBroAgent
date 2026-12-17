# 身份应用测试

覆盖身份登录、注册与外部身份应用服务的测试。

`test_account_deletion_service.py` 同时覆盖发件资格、一次性消费和暂停期间更换邮箱。用 `python -m pytest tests/app/application/identity -q` 验证。

`test_account_cleanup_service.py` 验证清理失败保留文件索引，提交后清除。

`test_authz_audit.py` 覆盖审计事件作用域、强制/尽力写入与查询隔离。

`test_authz_cache.py` 覆盖权限快照开关一致性、命中/未命中、版本失效、Redis 断连回源与数据库故障 503。

`test_assistant_style_service.py` 覆盖助理风格设置归一化与读写。

`test_mcp_service_token_service.py` 覆盖 MCP service_account 令牌的显式/发现端点、缓存与临期刷新。

`test_oidc_login_service.py` 覆盖 OIDC 登录编排（state/PKCE/交换/映射/fail-closed）。

`test_registration_service.py` 覆盖邮箱注册验证码、建号与已验证邮箱密码登录。

`test_third_party_login_service.py` 覆盖第三方登录、绑定与解绑。

`test_user_access_service.py` 覆盖登录后访问摘要（平台/组织权限码、组织权限摘要取「组织授予 ∩ 平台 user 上限」与退出组织回退平台权限、当前组织切换）。

`test_user_sso_mapping.py` 覆盖 OIDC 用户开通与本地绑定策略。
