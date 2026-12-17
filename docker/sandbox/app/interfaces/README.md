# 沙箱接口层（sandbox/app/interfaces）

沙箱 HTTP 协议层：路由聚合、端点实现、请求/响应 Schema、请求级依赖与统一错误响应。

## 目录内容

| 路径 | 职责 |
| --- | --- |
| `endpoints/` | 文件、Shell、Python 内核与 Supervisor 路由端点，见 [endpoints/README.md](./endpoints/README.md) |
| `schemas/` | 各端点请求/响应 DTO 与统一响应包装，见 [schemas/README.md](./schemas/README.md) |
| `errors/` | 统一异常类型与 FastAPI 异常处理器，见 [errors/README.md](./errors/README.md) |
| `service_dependencies.py` | 请求级依赖装配（配置、服务实例缓存） |

## 依赖边界

- 端点只做协议转换与参数校验，业务逻辑委托 `app/services/`；不直接操作容器进程。
- 错误统一转换为协议响应，不泄露内部路径与凭据。

## 验证

```bash
cd docker/sandbox
python -m pytest -q
```
