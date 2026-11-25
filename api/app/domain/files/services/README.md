# domain/files/services

文件展示策略、同步 Worker 与 VNC 状态跟踪。

## 目录结构

```text
services/
├── __init__.py  # 包入口
├── presentation.py  # 文件展示策略服务(抽离 + 外置 + 集中化校验)
├── sync_worker.py  # 文件同步后台服务(P1/P3/P2.5, 文件交付链路优化方案.md)
└── vnc_tracker.py  # VNC连接状态跟踪器(混合方案核心组件)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `presentation.py` | 文件展示策略服务(抽离 + 外置 + 集中化校验) |
| `sync_worker.py` | 文件同步后台服务(P1/P3/P2.5, 文件交付链路优化方案.md) |
| `vnc_tracker.py` | VNC连接状态跟踪器(混合方案核心组件) |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/files/README.md](../README.md)
