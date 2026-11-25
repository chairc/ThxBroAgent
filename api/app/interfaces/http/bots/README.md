# interfaces/http/bots

Bot 注册表与运行时路由。

## 目录结构

```text
bots/
├── __init__.py  # 包入口
└── bot_routes.py  # Bot 注册表路由（U1 只读目录 / U2 1v1 会话 / U3 管理面）
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `bot_routes.py` | Bot 注册表路由（U1 只读目录 / U2 1v1 会话 / U3 管理面） |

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
