# domain/app_config/repositories

应用配置与 MCP 服务配置仓储端口。

## 目录结构

```text
repositories/
├── __init__.py  # 包入口
├── app_config_repository.py  # 配置仓储端口。
└── mcp_server_repository.py  # MCP 服务配置仓储端口。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `app_config_repository.py` | 配置仓储端口。 |
| `mcp_server_repository.py` | MCP 服务配置仓储端口。 |

## 依赖与边界

- 只定义仓储端口（Protocol）；实现位于 `infrastructure/persistence/<业务域>/repositories/`。
- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/app_config/README.md](../README.md)
