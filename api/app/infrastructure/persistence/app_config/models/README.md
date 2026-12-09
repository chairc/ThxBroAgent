# infrastructure/persistence/app_config/models

应用配置与 MCP 服务 ORM 模型。

## 目录结构

```text
models/
├── __init__.py  # 包入口
├── llm_model.py  # 模型目录 ORM（模型清单 / 按天用量 / 逐轮审计）
└── mcp_server.py  # MCP服务配置ORM模型(配置落库)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `llm_model.py` | `llm_models`（官方/个人同表，含部分唯一索引）、`llm_usage_daily`、`llm_call_audit` 三张表。 |
| `mcp_server.py` | MCP服务配置ORM模型(配置落库) |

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
- 上层包：[infrastructure/persistence/app_config/README.md](../README.md)
