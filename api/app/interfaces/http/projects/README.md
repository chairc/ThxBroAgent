# interfaces/http/projects

项目路由：项目 CRUD 与会话归属调整。

## 目录结构

```text
projects/
├── __init__.py  # 包入口
└── project_routes.py  # 项目路由 - 项目CRUD + 会话归属调整(把对话移入/移出项目)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `project_routes.py` | 项目路由 - 项目CRUD + 会话归属调整(把对话移入/移出项目) |

## 依赖与边界

- 只做协议转换：参数校验 → 调用 `application` 服务 → 统一响应；不写业务规则。
- 不得直接访问数据库或基础设施客户端；跨层能力经应用服务注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/http/README.md](../README.md)
