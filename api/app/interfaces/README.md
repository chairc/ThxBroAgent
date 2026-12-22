# interfaces

接口层根：协议转换（HTTP/SSE/WS/Schema/中间件/错误映射），不含业务规则。

## 目录结构

```text
interfaces/
├── __init__.py  # 包入口
├── errors/  # 全局异常处理器与统一错误响应。
├── http/  # HTTP 路由根：20 个业务域路由，由 router.py 聚合到 /api。
├── middleware/  # 全局中间件：JWT 认证。
└── schemas/  # 请求/响应 DTO 与事件→SSE 投影 Schema 根。
```

## 模块与入口

本目录为聚合包，无独立实现模块；职责由下方子包承担。

## 子包

| 子包 | 职责 |
| --- | --- |
| [`errors/`](./errors/README.md) | 全局异常处理器与统一错误响应。 |
| [`http/`](./http/README.md) | HTTP 路由根：20 个业务域路由，由 router.py 聚合到 /api。 |
| [`middleware/`](./middleware/README.md) | 全局中间件：JWT 认证。 |
| [`schemas/`](./schemas/README.md) | 请求/响应 DTO 与事件→SSE 投影 Schema 根。 |

## 依赖与边界

- 只做协议转换：参数校验 → 调用 `application` 服务 → 统一响应；不写业务规则。
- 不得直接导入 `app.infrastructure` 或访问数据库/基础设施客户端；请求级资源（UoW、Redis、本地节点桥、任务回调管理器）经 `bootstrap/wiring/resources.py` 装配入口获取，由架构测试守护。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../README.md)
