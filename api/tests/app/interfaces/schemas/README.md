# 接口 Schema 测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_message_event_model_fields.py` | 消息事件模型字段契约（新增字段可选、默认值与旧载荷兼容，含 `is_heartbeat` 透传） |

## 验证

```bash
cd api
python -m pytest tests/app/interfaces/schemas -q
```
