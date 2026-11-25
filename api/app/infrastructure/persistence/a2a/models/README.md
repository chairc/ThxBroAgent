# infrastructure/persistence/a2a/models

A2A 入站与服务配置 ORM 模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── a2a_inbound.py  # A2A 入站 ORM 模型（U5）
└── a2a_server.py  # A2A服务配置ORM模型(配置落库)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `a2a_inbound.py` | A2A 入站 ORM 模型（U5） |
| `a2a_server.py` | A2A服务配置ORM模型(配置落库) |

## 依赖与边界

- ORM 模型与领域模型的映射层；不得承载业务规则。
- 不得 import `interfaces` / `application` / `bootstrap`；表结构变更必须配迁移。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/a2a/README.md](../README.md)
