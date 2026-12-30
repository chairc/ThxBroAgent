# api/tests/app/application/agents

`test_chat_admission.py` 在本地锁上验证聊天受理、排队参数、回放冲突与重连。用 `python -m pytest tests/app/application/agents -q` 运行本目录测试。

`test_error_fork.py` 验证首轮无记忆时的错误续跑和后续消息隔离。

`test_turn_audit.py` 验证有用量与无用量的异常审计，各只结算一次。

`test_assistant_style_wiring.py` 验证个性化回复风格与提示词装配：默认零注入、配置后按工作语言注入并保持顺序。

`test_model_vision_degrade.py` 验证模型视觉能力解析与含图片消息的降级提示。

`test_turn_model_injection.py` 验证每轮 `model_id` 注入、Bot 会话忽略选择与开关关闭零行为。

`test_personal_model_fallback.py` 验证仅个人模型场景下意图分类/检索重排回落本轮模型，以及无任何可用模型时任务创建阶段抛 46001。

`test_chat_stream_cursor.py` 验证输出流续传游标兜底：UUID/空游标回退 `0-0`，合法 Redis Stream ID 原样透传。

`test_sse_error_event_i18n.py` 验证失败轮 `ErrorEvent` 的 `hint` 按传入执行语言渲染（英/中），关闭态不填。
