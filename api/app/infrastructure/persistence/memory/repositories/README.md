# infrastructure/persistence/memory/repositories

用户长期记忆仓储实现（实现 domain 端口）。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
└── db_user_memory_repository.py  # 用户长期记忆PG仓储实现(L2, 双形态升级方案轨道三M1)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_user_memory_repository.py` | 用户长期记忆PG仓储实现(L2, 双形态升级方案轨道三M1)；`list_all`/`count_all` 支持 `active_only` 过滤与偏移分页 |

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
- 上层包：[infrastructure/persistence/memory/README.md](../README.md)
