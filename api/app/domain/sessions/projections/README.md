# domain/sessions/projections

轨迹回放视图与会话来源投影。

## 目录结构

```text
projections/
├── __init__.py  # 包入口
├── replay_view_builder.py  # S2 轨迹回放聚合视图构建器(replay_view, 纯函数)
└── session_origin.py  # 会话来源派生(只读投影, 无迁移)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `replay_view_builder.py` | S2 轨迹回放聚合视图构建器(replay_view, 纯函数；轮次/消息归类、事件归档与耗时收尾辅助) |
| `session_origin.py` | 会话来源派生(只读投影, 无迁移) |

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
