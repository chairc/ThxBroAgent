# infrastructure/persistence/bots/repositories

Bot 注册表仓储实现（实现 domain 端口）。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
└── db_bot_repository.py  # Bot 注册表 PostgreSQL 仓库实现（U1/U2）
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_bot_repository.py` | Bot 注册表 PostgreSQL 仓库实现（U1/U2） |

## 依赖与边界

- 实现 `domain/<业务域>/repositories/` 的仓储协议；SQL 与事务在本层收口。
- 不得 import `interfaces` / `application` / `bootstrap`；跨域查询经 UoW 或仓储组合。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[infrastructure/persistence/bots/README.md](../README.md)
