# infrastructure/persistence/projects/repositories

项目仓储实现（实现 domain 端口）。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
└── db_project_repository.py  # 基于Postgres的项目仓储实现
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_project_repository.py` | 基于Postgres的项目仓储实现 |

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
- 上层包：[infrastructure/persistence/projects/README.md](../README.md)

`db_project_repository.py` 按需使用 SELECT FOR UPDATE。
