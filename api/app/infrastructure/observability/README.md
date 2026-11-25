# infrastructure/observability

运行期指标采集适配。

## 目录结构

```text
observability/
├── __init__.py  # 包入口
└── runtime_gauges.py  # 运行时指标采集器(基础设施适配)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `runtime_gauges.py` | 运行时指标采集器(基础设施适配) |

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[infrastructure/README.md](../README.md)
