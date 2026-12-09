# application/app_config/usage

模型用量、每日配额与调用审计。

## 目录结构

```text
usage/
├── __init__.py  # 包入口
├── model_usage_service.py  # 用量/配额/审计服务
└── turn_usage_accumulator.py  # 单轮用量累加与落库
```

## 模块与入口

| 文件 | 主要类 | 说明 |
| --- | --- | --- |
| `model_usage_service.py` | `ModelUsageService` | 官方模型双上限预检（429/46002）、用量累加、聚合查询与审计清理。 |
| `turn_usage_accumulator.py` | `TurnUsageAccumulator` | 接入 `llm_usage_scope(extra_sink=...)`，任务结束统一落库。 |

## 约定

- 额度为 0 表示该项不限；个人模型不设配额但仍计量。
- 用量按 `Asia/Shanghai` 归日，审计保留 30 天（启动巡检清理）。

## 验证

```bash
cd api
python -m pytest -q
```
