# interfaces/http/sandbox

沙箱内部异步回调路由。

## 目录结构

```text
sandbox/
├── __init__.py  # 包入口
└── sandbox_callback_routes.py  # 沙箱回调端点(Batch 40 / 方向1: 沙箱异步任务通知)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `sandbox_callback_routes.py` | 沙箱回调端点(Batch 40 / 方向1: 沙箱异步任务通知) |

## 依赖与边界

- 只做协议转换：参数校验 → 调用 `application` 服务 → 统一响应；不写业务规则。
- 不得直接访问数据库或基础设施客户端；跨层能力经应用服务或 `bootstrap/wiring` 装配入口注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[interfaces/http/README.md](../README.md)
