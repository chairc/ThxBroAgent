# domain/agents/context

前序步骤上下文构建与轮次信号派生。

## 目录结构

```text
context/
├── __init__.py  # 包入口
├── step_context_builder.py  # 前序步骤上下文构建器(Batch 34 / , DRY重构; Batch 48 增强)
└── turn_signals.py  # 轮次信号派生(纯函数, 无 IO)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `step_context_builder.py` | 前序步骤上下文构建器(Batch 34 / , DRY重构; Batch 48 增强)；标题/警告/步骤行按 `language` 选择中英版本（默认中文） |
| `turn_signals.py` | 轮次信号派生(纯函数, 无 IO) |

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
- 上层包：[domain/agents/README.md](../README.md)
