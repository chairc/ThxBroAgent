# api/tests/app/application/agents

`test_chat_admission.py` 在本地锁上验证聊天受理、排队参数、回放冲突与重连。用 `python -m pytest tests/app/application/agents -q` 运行本目录测试。

`test_error_fork.py` 验证首轮无记忆时的错误续跑和后续消息隔离。
