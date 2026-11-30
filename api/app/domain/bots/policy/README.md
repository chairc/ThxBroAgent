# domain/bots/policy

Bot 预算与工具策略运行时视图。

## 目录结构

```text
policy/
├── __init__.py  # 包入口
├── budget.py  # U7 Bot 预算：token + 成本（单价换算）的执行期追踪与判定
└── tool_policy.py  # Bot 工具策略运行时视图（U2）
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `budget.py` | U7 Bot 预算：token + 成本（单价换算）的执行期追踪与判定 |
| `tool_policy.py` | Bot 工具策略运行时视图（U2）；`get_tools(language)` 透传语言并分别缓存中英 schema |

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
- 上层包：[domain/bots/README.md](../README.md)
