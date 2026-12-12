# 身份应用测试

覆盖身份登录、注册与外部身份应用服务的测试。

`test_account_deletion_service.py` 同时覆盖发件资格、一次性消费和暂停期间更换邮箱。用 `python -m pytest tests/app/application/identity -q` 验证。

`test_account_cleanup_service.py` 验证清理失败保留文件索引，提交后清除。
