# 沙箱 FastAPI 应用（sandbox/app）

运行在沙箱容器内的 FastAPI 服务，向云端 API 暴露文件、Shell、Python 内核与 Supervisor 管理接口；同时由 `sitecustomize` 为容器内 Python 进程自动配置 matplotlib 中文字体。

## 目录内容

| 路径 | 职责 |
| --- | --- |
| `main.py` | FastAPI 入口：应用创建、中间件、路由注册、异常处理与指标 |
| `core/` | 配置、Token 鉴权、中间件、指标与 matplotlib 字体配置，见 [core/README.md](./core/README.md) |
| `interfaces/` | HTTP 路由端点、请求/响应 Schema、依赖与统一异常，见 [interfaces/README.md](./interfaces/README.md) |
| `models/` | 文件、Shell 与 Supervisor 的请求/响应领域模型，见 [models/README.md](./models/README.md) |
| `services/` | 业务执行层（文件操作、Shell 会话、Python 内核、Supervisor），见 [services/README.md](./services/README.md) |

## 依赖边界

- 依赖仅限容器内 Python 标准库与 `requirements.txt` 声明的第三方包；不访问云端数据库/Redis。
- 状态仅属于当前会话/容器，禁止跨会话共享。
- 所有写操作受可选 `SANDBOX_API_TOKEN` 鉴权与路径校验约束。

## 验证

```bash
cd docker/sandbox
python -m pytest -q
```

接口契约快照由 [scripts/export_openapi.py](../scripts/export_openapi.py) 导出，修改端点/模型后必须刷新。
