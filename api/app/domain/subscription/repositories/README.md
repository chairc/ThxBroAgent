# domain/subscription/repositories

计划与订阅仓储端口。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
└── subscription_repository.py  # 计划查询/保存与订阅读写端口
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `subscription_repository.py` | `SubscriptionRepository`：计划列表/详情/默认计划、保存计划（权益全量覆盖）、生效订阅查询与批量查询、保存订阅（同主体旧 active 置 canceled）、按主体删除全部订阅（主体被删除时清理） |

## 依赖与边界

- 只定义仓储端口（Protocol）；实现位于 `infrastructure/persistence/subscription/repositories/`。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上层包：[domain/subscription/README.md](../README.md)
