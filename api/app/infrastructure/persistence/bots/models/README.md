# infrastructure/persistence/bots/models

Bot 注册表 ORM 模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
└── bot.py  # Bot 注册表 ORM 模型（U1）
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `bot.py` | Bot 注册表 ORM 模型（U1） |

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
- 上层包：[infrastructure/persistence/bots/README.md](../README.md)
