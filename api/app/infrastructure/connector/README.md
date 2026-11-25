# infrastructure/connector

桌面端本地节点桥：在线注册表与命令-响应通道。

## 目录结构

```text
connector/
├── __init__.py  # 包入口
└── local_node_bridge.py  # 本地节点桥 —— 桌面连接器(v3-P1最小切片)的云端侧: 在线注册表 + 命令-响应通道
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `local_node_bridge.py` | 本地节点桥 —— 桌面连接器(v3-P1最小切片)的云端侧: 在线注册表 + 命令-响应通道 |

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[infrastructure/README.md](../README.md)
