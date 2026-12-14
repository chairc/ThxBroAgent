# 身份应用测试

覆盖身份登录、注册与外部身份应用服务的测试。

`test_account_deletion_service.py` 同时覆盖发件资格、一次性消费和暂停期间更换邮箱。用 `python -m pytest tests/app/application/identity -q` 验证。

`test_account_cleanup_service.py` 验证清理失败保留文件索引，提交后清除。

`test_authz_audit.py` 覆盖审计事件作用域、强制/尽力写入与查询隔离。

`test_authz_cache.py` 覆盖权限快照开关一致性、命中/未命中、版本失效、Redis 断连回源与数据库故障 503。
