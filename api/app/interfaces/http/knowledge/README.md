# interfaces/http/knowledge

知识库路由：库 CRUD、文档导入与检索预览。

## 目录结构

```text
knowledge/
├── __init__.py  # 包入口
└── knowledge_routes.py  # 知识库路由 - 库CRUD + 文档导入管理 + 检索预览
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `knowledge_routes.py` | 知识库路由 - 库CRUD + 文档导入管理 + 检索预览 |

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
