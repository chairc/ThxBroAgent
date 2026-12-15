# api/tests/app/infrastructure/persistence/identity

`test_deleted_session_assets.py` 验证会话事件清理、共享引用和失败冷却。运行 `python -m pytest tests/app/infrastructure/persistence/identity -q`。

`test_deleted_session_assets.py` 断言清理涵盖两个事件来源。

`test_third_party_models.py` 验证第三方登录 ORM 模型映射与唯一约束。
