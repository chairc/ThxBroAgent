# domain/subscription/services

订阅域领域服务：只放与框架、数据库无关的纯函数。

## 目录结构

```text
services/
├── __init__.py  # 包入口
└── entitlement_resolver.py  # 有效权益解析
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `entitlement_resolver.py` | `resolve_effective_plan`：组织订阅 → 用户订阅 → 默认计划，返回 (计划 key, 来源, 权益键值表) |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 只返回权益，不返回权限码。

## 验证

```bash
cd api
python -m pytest tests/app/domain/subscription -q
```

## 相关

- 上层包：[domain/subscription/README.md](../README.md)
