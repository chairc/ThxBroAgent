# infrastructure/persistence/app_config

应用配置、模型目录与 MCP 服务持久化适配：ORM 模型与仓储实现。

## 目录结构

```text
app_config/
├── __init__.py  # 包入口
├── models/  # 应用配置、模型目录与 MCP 服务 ORM 模型。
└── repositories/  # 应用配置、模型目录与 MCP 服务仓储实现（实现 domain 端口）。
```

## 模块与入口

本目录为聚合包，无独立实现模块；职责由下方子包承担。

## 子包

| 子包 | 职责 |
| --- | --- |
| [`models/`](./models/README.md) | 应用配置与 MCP 服务 ORM 模型。 |
| [`repositories/`](./repositories/README.md) | 应用配置与 MCP 服务仓储实现（实现 domain 端口）。 |

## 依赖与边界

- 实现 `domain/<业务域>/repositories/` 的仓储协议；ORM 模型仅在本层使用。
- 不得 import `interfaces` / `application` / `bootstrap`；跨域查询经 UoW 或仓储组合。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[infrastructure/persistence/README.md](../README.md)
