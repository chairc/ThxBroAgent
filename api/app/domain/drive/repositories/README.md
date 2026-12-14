# domain/drive/repositories

文件库仓储端口。

## 目录结构

```text
repositories/
├── __init__.py              # 包入口
└── drive_repository.py      # DriveRepository 协议
```

## 模块与入口

| 文件 | 主要类 | 说明 |
| --- | --- | --- |
| `drive_repository.py` | `DriveRepository` | 树节点、正文、共享、外链、收藏、用量与配额的持久化边界 |

## 依赖与边界

- 只定义 Protocol，不引入 SQLAlchemy 或具体数据库实现。
- 实现位于 `infrastructure/persistence/drive/repositories/`，由 `DBUnitOfWork` 装配。

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/persistence/drive -q
```

## 相关

- 上层包：[domain/drive/README.md](../README.md)
