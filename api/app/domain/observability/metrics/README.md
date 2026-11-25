# domain/observability/metrics

会话级指标收集与持久化。

## 目录结构

```text
metrics/
├── __init__.py  # 包入口
├── collector.py  # 会话级指标收集器(,运维可观测性基础)
└── persister.py  # 指标持久化层(Batch 40 / 方向2+3: 指标 Redis 持久化)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `collector.py` | 会话级指标收集器(,运维可观测性基础) |
| `persister.py` | 指标持久化层(Batch 40 / 方向2+3: 指标 Redis 持久化) |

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
- 上层包：[domain/observability/README.md](../README.md)
