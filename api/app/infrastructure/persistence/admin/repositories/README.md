# infrastructure/persistence/admin/repositories

管理端权限与系统设置仓储实现（实现 domain 端口）。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── db_permission_repository.py  # 用户MCP/A2A平台权限PostgreSQL仓库实现
└── db_system_setting_repository.py  # 系统设置Postgres仓储实现
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_permission_repository.py` | 用户MCP/A2A平台权限PostgreSQL仓库实现 |
| `db_system_setting_repository.py` | 系统设置Postgres仓储实现 |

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
- 上层包：[infrastructure/persistence/admin/README.md](../README.md)
