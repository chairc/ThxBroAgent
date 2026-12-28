# bootstrap

组合根：只做对象构造、依赖装配与进程生命周期编排，不含业务规则。

## 目录结构

```text
bootstrap/
├── __init__.py  # 包入口
├── lifecycle.py  # 进程生命周期编排：启动/关闭钩子的唯一入口。
└── wiring/  # 按业务域拆分的依赖工厂：把基础设施实现装配到应用服务与端口上，单例语义保持不变。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `lifecycle.py` | 进程生命周期编排：启动/关闭钩子的唯一入口；内部按阶段拆为 `_bootstrap_foundation`（日志/迁移/Redis/Postgres/种子/覆盖层/技能缓存）、`_initialize_sandbox_runtime`（沙箱池/孤儿清理/TTL/文件同步）、`_start_background_workers` 与逆序 `_stop_background_workers`/`_shutdown_runtime_services`，单步失败仅降级不阻断 |

## 子包

| 子包 | 职责 |
| --- | --- |
| [`wiring/`](./wiring/README.md) | 按业务域拆分的依赖工厂：把基础设施实现装配到应用服务与端口上，单例语义保持不变。 |

## 依赖与边界

- 可依赖全部业务层与基础设施层完成装配；不得包含业务规则。
- 业务代码不得反向 import `bootstrap`（独立脚本启动装配除外）。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../README.md)
