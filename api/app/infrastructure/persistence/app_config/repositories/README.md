# infrastructure/persistence/app_config/repositories

应用配置与 MCP 服务仓储实现（实现 domain 端口）。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── db_mcp_server_repository.py  # MCP服务配置PostgreSQL仓库实现(配置落库)
└── file_app_config_repository.py  # 文件配置仓储实现。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_mcp_server_repository.py` | MCP服务配置PostgreSQL仓库实现(配置落库) |
| `file_app_config_repository.py` | 文件配置仓储实现。 |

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
- 上层包：[infrastructure/persistence/app_config/README.md](../README.md)
