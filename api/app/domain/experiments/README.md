# domain/experiments

实验分组解析：预算策略 A/B 实验。

## 目录结构

```text
experiments/
├── __init__.py  # 包入口
└── experiment_resolver.py  # 实验分组解析器(Batch 40 / 方向2: 预算调整策略 A/B 测试)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `experiment_resolver.py` | 实验分组解析器(Batch 40 / 方向2: 预算调整策略 A/B 测试) |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。
- 实验配置（`experiments.yaml` 读取与部署路径探测）由组合根经 `domain/ports/runtime/providers.load_experiment_config` 提供，领域侧只做分组解析与默认预算降级，不直接读取配置文件。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[domain/README.md](../README.md)
