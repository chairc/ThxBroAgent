# infrastructure/persistence/drive

文件库持久化适配：ORM 模型与仓储实现。

## 目录结构

```text
drive/
├── __init__.py      # 包入口
├── models/          # 文件库 ORM 模型
└── repositories/    # 文件库仓储实现（实现 domain 端口）
```

## 模块与入口

本目录为聚合包，无独立实现模块；职责由下方子包承担。

## 子包

| 子包 | 职责 |
| --- | --- |
| [`models/`](./models/README.md) | 文件库树、正文、共享、外链、收藏、用量与配额 ORM 模型。 |
| [`repositories/`](./repositories/README.md) | `DBDriveRepository`：树遍历、共享继承、用量原子更新。 |

## 依赖与边界

- 实现 `domain/drive/repositories/drive_repository.py` 的仓储协议；ORM 模型仅在本层使用。
- 不得 import `interfaces` / `application` / `bootstrap`；跨域查询经 UoW 或仓储组合。

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/persistence/drive -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[infrastructure/persistence/README.md](../README.md)
