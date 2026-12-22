# interfaces/http/connectors

桌面连接器 WSS 接入路由。

## 目录结构

```text
connectors/
├── __init__.py  # 包入口
└── connector_routes.py  # 本地节点连接路由(轨道二v3-P1最小切片) - 桌面连接器EXE的WSS接入端点
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `connector_routes.py` | 本地节点连接路由(轨道二v3-P1最小切片) - 桌面连接器EXE的WSS接入端点 |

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
