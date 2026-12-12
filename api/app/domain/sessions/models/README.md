# domain/sessions/models

会话、消息、计划、事件与排队模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── event.py  # 会话事件领域模型。
├── message.py  # 消息与附件模型。
├── plan.py  # 计划与步骤模型。
├── session.py  # 会话领域模型。
└── session_queue.py  # 会话排队消息领域模型
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `event.py` | 会话事件领域模型（含反问候选答案 `ask_options`）。 |
| `message.py` | 消息与附件模型。 |
| `plan.py` | 计划与步骤模型。 |
| `session.py` | 会话领域模型。 |
| `session_queue.py` | 会话排队消息领域模型 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/sessions/README.md](../README.md)

`session.py` 统一任务账本活跃状态集合。
