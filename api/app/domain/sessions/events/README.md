# domain/sessions/events

Flow 事件泵与工具事件展示。

## 目录结构

```text
events/
├── __init__.py  # 包入口
├── flow_event_pump.py  # 7.0巨类拆分(AgentTaskRunner → 协作组件): Flow事件泵。
└── tool_event_presenter.py  # 7.0巨类拆分(AgentTaskRunner → 协作组件): 工具事件展示器。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `flow_event_pump.py` | 7.0巨类拆分(AgentTaskRunner → 协作组件): Flow事件泵。 |
| `tool_event_presenter.py` | 7.0巨类拆分(AgentTaskRunner → 协作组件): 工具事件展示器。 |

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
