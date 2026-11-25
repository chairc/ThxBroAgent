# infrastructure

基础设施层根：实现 domain 端口，由 bootstrap 装配；不反向依赖 interfaces/application。

## 目录结构

```text
infrastructure/
├── __init__.py  # 包入口
├── db_sanitize.py  # PostgreSQL JSONB 数据清洗工具
├── connector/  # 桌面端本地节点桥：在线注册表与命令-响应通道。
├── external/  # 外部能力适配器包：LLM、搜索、浏览器、沙箱、对象存储、SSO、消息队列等。
├── logging/  # 日志系统初始化。
├── observability/  # 运行期指标采集适配。
├── persistence/  # 持久化适配根：ORM 基类、模型注册与 Unit of Work。
├── security/  # 用户自建凭证落库加密。
└── storage/  # Redis/Postgres 客户端、分布式锁/信号量、缓存与句柄注册表。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `db_sanitize.py` | PostgreSQL JSONB 数据清洗工具 |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`connector/`](./connector/README.md) | 桌面端本地节点桥：在线注册表与命令-响应通道。 |
| [`external/`](./external/README.md) | 外部能力适配器包：LLM、搜索、浏览器、沙箱、对象存储、SSO、消息队列等。 |
| [`logging/`](./logging/README.md) | 日志系统初始化。 |
| [`observability/`](./observability/README.md) | 运行期指标采集适配。 |
| [`persistence/`](./persistence/README.md) | 持久化适配根：ORM 基类、模型注册与 Unit of Work。 |
| [`security/`](./security/README.md) | 用户自建凭证落库加密。 |
| [`storage/`](./storage/README.md) | Redis/Postgres 客户端、分布式锁/信号量、缓存与句柄注册表。 |

## 依赖与边界

- 遵循 `api/app/README.md` 的分层与依赖方向约定。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../README.md)
