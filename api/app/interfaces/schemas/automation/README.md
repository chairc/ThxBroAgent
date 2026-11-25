# interfaces/schemas/automation

自动化任务与例程 Schema。

## 目录结构

```text
automation/
├── __init__.py  # 包入口
├── automation.py  # 自动化任务请求/响应Schema: 定时任务 / 模板任务 / 任务执行记录
└── routine.py  # Q5例程请求/响应Schema(风格对齐 interfaces/schemas/automation.py)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `automation.py` | 自动化任务请求/响应Schema: 定时任务 / 模板任务 / 任务执行记录 |
| `routine.py` | Q5例程请求/响应Schema(风格对齐 interfaces/schemas/automation.py) |

## 依赖与边界

- 只定义请求/响应 DTO 与事件→SSE 投影；不得包含 IO、业务决策或数据库访问。
- 字段变更遵循契约只增不改：新增字段可选且有默认值，前端对缺字段降级。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/schemas/README.md](../README.md)
