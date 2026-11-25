# infrastructure/persistence/sessions/models

会话与事件 ORM 模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── session.py  # 会话 ORM 模型。
├── session_event.py  # 会话事件表ORM模型(T2.1, 1000人并发方案)
└── session_message_queue.py  # 会话排队消息 ORM 模型
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `session.py` | 会话 ORM 模型。 |
| `session_event.py` | 会话事件表ORM模型(T2.1, 1000人并发方案) |
| `session_message_queue.py` | 会话排队消息 ORM 模型 |

## 依赖与边界

- ORM 模型与领域模型的映射层；不得承载业务规则。
- 不得 import `interfaces` / `application` / `bootstrap`；表结构变更必须配迁移。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/sessions/README.md](../README.md)
